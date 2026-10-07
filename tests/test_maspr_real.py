"""Real upstream MASPR through the batch driver (T190): ESM-2 650M, ``maspr_model.pt``, ``aden_predict``.

Integration tier: it needs what ``funsuite setup`` installs (the pinned clone, the model, the platform
``aden_predict``, the ESM-2 files in the torch cache and the ``funsuite-maspr`` environment, reached
through ``FUNSUITE_MASPR_ENV``) and skips naming what is missing. One driver process loads the model
(~5.5 GB resident, ~15 s with the weights in the page cache, ~50 s cold on CPU); a test that sends
follow-up queries runs two (the batch, then the same sequences one by one to compare).
"""

from __future__ import annotations

import csv

import pytest

from funsuite_bgc_np.maspr import (
    MASPR_DEFAULT_K,
    MasprDriver,
    MasprQuery,
    check_maspr_health,
    load_upstream_substrate_smiles,
    maspr_root,
)

pytestmark = pytest.mark.integration

#: Column of MASPR's own training table that holds the full adenylation domain (~550-575 aa), which is
#: what ``aden_predict`` aligns; antiSMASH's shorter features are rejected (``MASPR_DEFAULT_FLANK``).
TRAINING_TABLE = "adomain_context_training_data.tsv"
SEQUENCE_COLUMN = "adomain_sequence"


def _training_a_domains(count: int) -> list[str]:
    path = maspr_root() / TRAINING_TABLE
    if not path.is_file():
        pytest.skip(f"MASPR training table not found at {path}: run 'funsuite setup'")
    with open(path, encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle, delimiter="\t")
        if SEQUENCE_COLUMN not in (rows.fieldnames or []):
            pytest.skip(f"{path} has no {SEQUENCE_COLUMN} column")
        sequences = [row[SEQUENCE_COLUMN] for _, row in zip(range(count), rows, strict=False) if row[SEQUENCE_COLUMN]]
    return sequences


def test_the_real_driver_ranks_real_a_domains_and_relays_upstreams_refusals() -> None:
    health = check_maspr_health()
    if not health["ready"]:
        pytest.skip("MASPR is not ready on this host: " + "; ".join(health["errors"]))
    first, second = _training_a_domains(2)
    driver = MasprDriver()

    answers = driver.predict_many([first, second, "ACDEFGHIKLMNPQRSTVWY", first], k=MASPR_DEFAULT_K)

    assert driver.runs == 1  # one process, the model loaded once
    labels = load_upstream_substrate_smiles()  # upstream's own label -> SMILES table
    for ranking in (answers[0], answers[1], answers[3]):
        assert isinstance(ranking, list) and len(ranking) == 1  # one A-domain in an A-domain
        assert len(ranking[0]) == MASPR_DEFAULT_K and set(ranking[0]) <= set(labels)
    # a message upstream raised for a sequence with no A-domain, relayed verbatim (never a ranking)
    assert isinstance(answers[2], str) and answers[2]
    # the same sequence gives the same ranking inside one process
    assert answers[0] == answers[3]


def test_the_real_driver_asks_a_follow_up_only_when_its_parent_does_not_match() -> None:
    """T194: one process answers a batch whose follow-ups depend on upstream's own answers, and every
    answer equals the one upstream gives the same sequence asked on its own."""
    health = check_maspr_health()
    if not health["ready"]:
        pytest.skip("MASPR is not ready on this host: " + "; ".join(health["errors"]))
    first, second, third = _training_a_domains(3)
    junk = "ACDEFGHIKLMNPQRSTVWY"
    head = first[:300]  # what antiSMASH's feature gives: upstream usually refuses it
    driver = MasprDriver()

    answers = driver.ask(
        [
            MasprQuery(first, 1, (third,)),           # one A-domain, one expected: `third` is not asked
            MasprQuery(first + second, 1, (second,)),  # two where one was expected: `second` is asked
            MasprQuery(junk, 1, (head,)),              # upstream refuses it: `head` is asked
        ],
        k=MASPR_DEFAULT_K,
    )

    assert driver.runs == 1  # one process, the model loaded once, whatever the answers were
    assert third not in answers
    assert len(answers[first]) == 1 and len(answers[first + second]) == 2
    assert isinstance(answers[second], list) and len(answers[second]) == 1
    assert isinstance(answers[junk], str) and head in answers
    alone = MasprDriver()
    assert alone.predict_many(list(answers), k=MASPR_DEFAULT_K) == list(answers.values())
