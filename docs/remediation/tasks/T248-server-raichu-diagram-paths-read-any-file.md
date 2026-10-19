# T248 · Server: the RAIChU diagram paths of a report are read wherever they point (any file, any extension)

**Status:** todo (found by T246, 2026-10-19; not started; the approach needs the user's go)

**Feature:** Web security

Found by T246. `server/pipeline_runner.py` `_embed_svgs` embeds RAIChU's drawings in the dataset the page loads (`raichu_product_svg_content`, `raichu_pathway_svg_content`) by reading the paths the Step 2 report records, `raichu_product_svg` and `raichu_pathway_svg`, with `_read_svg` (`Path(...).is_file()` then `read_text`). Those paths are absolute pointers (data dictionary §0b) and nothing checks them: no `.svg` suffix, no "inside the sample's results tree". So an edited `step2_predictions.json` in a shared or downloaded results tree makes the unauthenticated local server read any UTF-8 file the user can read and send it in `/api/results`. Checked on the T246 branch: `_embed_svgs({"structure_route": "A_ASSEMBLE", "raichu_product_svg": "<scratch>/secret.txt"}, "BGC_X", None, [])` put the text file's content in `raichu_product_svg_content`, with no warning. T246 makes the page show that content only as an image (a text file draws nothing and runs nothing), but the JSON still carries it to whoever can reach the server (127.0.0.1 by default; anyone on the network with `--host 0.0.0.0`). The report can also carry `raichu_product_svg_content` / `raichu_svg` inline, which the server passes on as it is (the page shows them as images since T246).

T245 already limits the hint drawings to a relative `.svg` path that stays inside the sample's tree (`_embed_hint_svgs`: `Path(relative).suffix == ".svg"`, `drawing.resolve().is_relative_to(tree.resolve())`).

Proposal, for the user to decide: read a RAIChU diagram only when its path ends in `.svg` and resolves inside the sample's results tree (the report directory's parent, T138), else fall back to the `structures/raichu/<bgc>_raichu_*.svg` lookup the function already has (`svg_folder`, which also serves a relocated tree, since the recorded absolute path then points at the old place), and record a `step2_warnings`-style warning naming the refused path; a test with a path outside the tree, a non-`.svg` path and a link that leaves the tree. Open question: whether an inline `raichu_*_svg_content` in a report is kept (an older web-written dataset carries it) or dropped in favour of the file.

Files: `src/funsuite_bgc_np/server/pipeline_runner.py` (`_embed_svgs`, `_read_svg`), `tests/test_pipeline_runner.py`, `docs/data_dictionary.md` §0b, CLAUDE.md (the server security Gotcha).
