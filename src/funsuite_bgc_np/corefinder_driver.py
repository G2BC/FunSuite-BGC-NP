"""Run BGC-Finder's ``main.py`` with strict, offline checkpoint loading (T42).

What :func:`funsuite_bgc_np.corefinder.annotate_with_corefinder` executes inside the
``funsuite-corefinder`` environment::

    python -m funsuite_bgc_np.corefinder_driver <source_dir> annotate -i <in.gbk> -o <out/> \\
        -m <model_dir> -p <out/> -of <in.gbk> -gf <out/>
    python -m funsuite_bgc_np.corefinder_driver --verify-checkpoints <model_dir>

Upstream ``annotate.py`` hard-codes
``EsmModel.from_pretrained('facebook/esm2_t33_650M_UR50D', output_hidden_states=True)``,
``EsmTokenizer.from_pretrained(...)`` and
``RobertaForTokenClassification.from_pretrained(<model_dir>/corefinder_model)``. Instead of
rewriting that file inside the checkout (what FunSuite did before T42), this driver wraps
those three ``from_pretrained`` entry points in the running process so that

* the ESM-2 embedder and tokenizer resolve at the pinned revision
  (:data:`~funsuite_bgc_np.corefinder.ESM_REVISION`) from the cache that ``funsuite setup``
  filled; the caller sets ``HF_HOME`` and ``HF_HUB_OFFLINE=1``;
* the embedder is built without its pooler (``add_pooling_layer=False``): the published
  ESM-2 checkpoint carries no pooler weights and CoreFinder reads only
  ``hidden_states[33]``, so the upstream default would add two randomly initialised,
  never-used tensors and a warning;
* every load returns its loading report and the run aborts on any missing, mismatched or
  unexpected key. The only tolerated unexpected keys are ESM-2's masked-LM head
  (``lm_head.*``): part of the ``EsmForMaskedLM`` checkpoint, not of ``EsmModel``, and
  never executed by CoreFinder.

Every upstream argument is forwarded unchanged; the upstream code path is not modified.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .corefinder import ESM_REPOSITORY, ESM_REVISION, esm_cache_home

#: Checkpoint keys ``EsmModel`` legitimately does not consume (see the module docstring).
ESM_TOLERATED_UNEXPECTED_PREFIXES = ("lm_head.",)
_REPORT_KEYS = ("missing_keys", "unexpected_keys", "mismatched_keys")


def loading_report_errors(
    name: str,
    info: dict[str, Any],
    tolerated_unexpected_prefixes: tuple[str, ...] = (),
) -> list[str]:
    """Describe every way ``info`` (a ``from_pretrained`` loading report) deviates from the checkpoint."""
    missing = sorted(str(key) for key in info.get("missing_keys") or [])
    unexpected = sorted(
        str(key)
        for key in info.get("unexpected_keys") or []
        if not str(key).startswith(tolerated_unexpected_prefixes)
    )
    mismatched = sorted(
        str(key[0] if isinstance(key, (tuple, list)) else key)
        for key in info.get("mismatched_keys") or []
    )
    error_msgs = [str(message) for message in info.get("error_msgs") or []]
    errors: list[str] = []
    if missing:
        errors.append(
            f"{name}: {len(missing)} weight(s) absent from the checkpoint would be randomly "
            f"initialised: {', '.join(missing)}"
        )
    if unexpected:
        errors.append(
            f"{name}: {len(unexpected)} checkpoint weight(s) not consumed by the network: "
            f"{', '.join(unexpected)}"
        )
    if mismatched:
        errors.append(
            f"{name}: {len(mismatched)} weight(s) with a shape mismatch: {', '.join(mismatched)}"
        )
    if error_msgs:
        errors.append(f"{name}: loader errors: {'; '.join(error_msgs)}")
    return errors


def check_loading_report(
    name: str,
    info: dict[str, Any],
    tolerated_unexpected_prefixes: tuple[str, ...] = (),
) -> None:
    """Raise ``RuntimeError`` unless the executed network equals the checkpoint."""
    errors = loading_report_errors(name, info, tolerated_unexpected_prefixes)
    if errors:
        raise RuntimeError(
            "CoreFinder checkpoint mismatch: the executed network would not equal the "
            "published one.\n  "
            + "\n  ".join(errors)
            + "\nRun CoreFinder in the pinned workflow/envs/corefinder.yaml environment "
            "(transformers 4.41.2) and re-run 'funsuite setup' if the assets changed."
        )


def _wrap_from_pretrained(
    cls: type,
    *,
    defaults: dict[str, Any],
    tolerated_unexpected_prefixes: tuple[str, ...] | None,
) -> None:
    """Replace ``cls.from_pretrained`` with a strict variant (``None`` tolerance: no report)."""
    original = cls.from_pretrained.__func__

    def from_pretrained(klass: type, name_or_path: Any, *args: Any, **kwargs: Any) -> Any:
        for key, value in defaults.items():
            kwargs.setdefault(key, value)
        if tolerated_unexpected_prefixes is None:
            return original(klass, name_or_path, *args, **kwargs)
        kwargs["output_loading_info"] = True
        model, info = original(klass, name_or_path, *args, **kwargs)
        check_loading_report(
            f"{klass.__name__}({name_or_path})", info, tolerated_unexpected_prefixes
        )
        return model

    from_pretrained._funsuite_strict = True  # type: ignore[attr-defined]
    from_pretrained.__wrapped__ = original  # type: ignore[attr-defined]
    cls.from_pretrained = classmethod(from_pretrained)  # type: ignore[method-assign]


def install_strict_loading(
    classes: Iterable[type] | None = None, esm_revision: str = ESM_REVISION
) -> None:
    """Wrap ``(EsmModel, EsmTokenizer, RobertaForTokenClassification).from_pretrained``.

    ``classes`` exists for tests; by default the three transformers classes are wrapped.
    Idempotent.
    """
    if classes is None:
        from transformers import EsmModel, EsmTokenizer, RobertaForTokenClassification

        classes = (EsmModel, EsmTokenizer, RobertaForTokenClassification)
    esm_model, esm_tokenizer, classifier = tuple(classes)
    for cls in (esm_model, esm_tokenizer, classifier):
        current = cls.__dict__.get("from_pretrained")
        if isinstance(current, classmethod) and getattr(
            current.__func__, "_funsuite_strict", False
        ):
            return
    _wrap_from_pretrained(
        esm_model,
        defaults={"add_pooling_layer": False, "revision": esm_revision},
        tolerated_unexpected_prefixes=ESM_TOLERATED_UNEXPECTED_PREFIXES,
    )
    _wrap_from_pretrained(
        esm_tokenizer,
        defaults={"revision": esm_revision},
        tolerated_unexpected_prefixes=None,
    )
    _wrap_from_pretrained(classifier, defaults={}, tolerated_unexpected_prefixes=())


def verify_checkpoints(model_dir: str | Path, esm_revision: str = ESM_REVISION) -> list[str]:
    """Load both checkpoints as upstream does, print their loading reports, return the errors."""
    from transformers import EsmModel, RobertaForTokenClassification

    classifier_dir = Path(model_dir) / "corefinder_model"
    _, info = RobertaForTokenClassification.from_pretrained(
        str(classifier_dir), output_loading_info=True
    )
    print(f"{classifier_dir}: {json.dumps({key: info.get(key, []) for key in _REPORT_KEYS})}")
    errors = loading_report_errors(f"RobertaForTokenClassification({classifier_dir})", info)

    _, info = EsmModel.from_pretrained(
        ESM_REPOSITORY,
        revision=esm_revision,
        output_hidden_states=True,
        add_pooling_layer=False,
        output_loading_info=True,
    )
    print(f"{ESM_REPOSITORY}@{esm_revision}: {json.dumps({key: info.get(key, []) for key in _REPORT_KEYS})}")
    errors += loading_report_errors(
        f"EsmModel({ESM_REPOSITORY})", info, ESM_TOLERATED_UNEXPECTED_PREFIXES
    )
    return errors


USAGE = (
    "usage: python -m funsuite_bgc_np.corefinder_driver <bgc-finder source dir> <upstream args...>\n"
    "       python -m funsuite_bgc_np.corefinder_driver --verify-checkpoints <model dir>"
)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(USAGE, file=sys.stderr)
        return 2
    if argv[0] == "--verify-checkpoints":
        if len(argv) != 2:
            print(USAGE, file=sys.stderr)
            return 2
        # Same offline cache as a run; callers may export these before starting Python.
        os.environ.setdefault("HF_HOME", str(esm_cache_home()))
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        errors = verify_checkpoints(argv[1])
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(
            "checkpoint mismatch" if errors else "checkpoints match the executed network"
        )
        return 1 if errors else 0

    source_dir = Path(argv[0]).expanduser().resolve()
    if not (source_dir / "main.py").is_file():
        print(f"BGC-Finder main.py not found in {source_dir}", file=sys.stderr)
        return 2
    sys.path.insert(0, str(source_dir))
    install_strict_loading()
    import main as upstream  # BGC-Finder's main.py

    sys.argv = [str(source_dir / "main.py"), *argv[1:]]
    upstream.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
