# Deep-PK API answers (recorded 2026-09-28)

Raw HTTP bodies the public Deep-PK service returned, byte for byte, recorded with `curl` on
2026-09-28 between 17:54 and 18:02 UTC (T91). Endpoint: `https://biosig.lab.uq.edu.au/deeppk/api/predict`
(documentation: <https://biosig.lab.uq.edu.au/deeppk/api_docs>; upstream sample scripts:
Bitbucket snippet `ascherslab/Bz6e4b`, `deeppk_api_post.py` and `deeppk_api_get.py`, 2022-12-27).
Deep-PK: Myung, de Sá & Ascher 2024, *Nucleic Acids Res.* 52(W1): W469-W475, DOI
[10.1093/nar/gkae254](https://doi.org/10.1093/nar/gkae254). No e-mail address or other personal
data was sent, so nothing needed sanitising; response headers are not kept (their status lines
are listed below). `tests/test_deeppk.py` replays these files through a fake transport.

| file | request | answer |
| --- | --- | --- |
| `submit_pred_type_ADMET_http400.json` | `POST` multipart `smiles=CC(=O)Oc1ccccc1C(=O)O`, `pred_type=ADMET` (the documented default spelling) | `HTTP 400`, `application/json` |
| `submit_aspirin_job_id.json` | `POST` multipart `smiles=CC(=O)Oc1ccccc1C(=O)O`, `pred_type=admet` | `HTTP 200`, job `admet_1790618056.4380455` |
| `poll_query_string_http500.json` | `GET {endpoint}?job_id=admet_1790618056.4380455` (query string) while that job ran | `HTTP 500` |
| `poll_running.json` | `GET {endpoint}` with the form body `job_id=admet_1790618056.4380455` (`curl -X GET --data-urlencode`), 24 s after submission | `HTTP 200` |
| `poll_done_aspirin.json` | the same poll, 75 s after submission | `HTTP 200`: a JSON string holding `{"0": {...}}`, 73 endpoints |
| `submit_invalid_smiles_refused.json` | `POST` multipart `smiles=not-a-smiles`, `pred_type=admet` | `HTTP 200`, no job |
| `poll_batch_with_invalid_smiles_error.json` | poll of job `admet_1790618172.9686368`, submitted as `smiles_file` = `SMILES` / `CC(=O)Oc1ccccc1C(=O)O` / `Cn1cnc2c1c(=O)n(C)c(=O)n2C` / `not-a-smiles`; `running` for 2 min 51 s, this answer by 3 min 38 s | `HTTP 200` |
| `poll_done_caffeine_aspirin.json` | poll of job `admet_1790618415.4170666`, submitted as `smiles_file` = `SMILES` / `Cn1cnc2c1c(=O)n(C)c(=O)n2C` / `OC(=O)c1ccccc1OC(C)=O` (aspirin written differently); answer by 111 s | `HTTP 200`: records `"0"` (caffeine) and `"1"` (aspirin), each echoing its SMILES verbatim; aspirin's 73 values equal those of `poll_done_aspirin.json` |
| `poll_unknown_job_http500.json` | poll with the form body `job_id=admet_1000000000.0` (no such job) | `HTTP 500` |
