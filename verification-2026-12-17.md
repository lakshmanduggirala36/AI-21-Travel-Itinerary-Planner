# Verified validation regression and deployment check — 17 Dec 2026

## Actual offline execution (ChatGPT-assisted)
Python 3.12.16, pandas 2.2.3. The test program extracts the three real helper definitions from checked-in `app.py` via AST, without running Streamlit startup or calling Groq. Synthetic rows are used for deterministic edge cases.

Command: `python -m unittest discover -s tests -v`

| Version | Result |
|---|---|
| Original downloaded app.py | 8 passed, 2 failed |
| Corrected app.py | 10 passed, 0 failed |
| Corrected Python syntax (`python -m py_compile app.py`) | Passed |

Failures: `test_malformed_day_rejected` and `test_missing_place_ids_rejected` both returned an empty errors list for invalid structures. The AI-assisted patch rejects non-object days and requires an explicit list; a deliberately empty list is still supported for rest days. The regression tests also check valid CSV-derived cost, unknown and repeated IDs, closing days, 8-hour limit, budget, and fenced JSON.

## Actual live browser check (before this patch was deployed)
Public app: [WanderWise](https://ai-21-travel-itinerary-planner-6ntc498cltyqwdtkbz3ykx.streamlit.app/)
- Opened on 17 Dec 2026: **PASS** — planner settings and metrics rendered (10 attractions, 8 cities).
- Generated itinerary with default inputs: Agra, 2 days, 17 Dec 2026, INR 1500, Historical, model openai/gpt-oss-20b. One matching attraction found.
- Generation: **FAIL (configuration)** — expanded error stated Groq API key not found. No model answer was obtained.
- No download or full generation success is claimed.

Owner action: open Streamlit Community Cloud, select the deployed application, Manage app / Settings / Secrets, enter a valid key under `GROQ_API_KEY` (never commit it), save, restart if needed, retry generation. Verify a real itinerary and download before marking the end-to-end test passed. The host may sleep after inactivity; the public app loaded during this check. Deployment logs and post-patch hosting status are not verified.
