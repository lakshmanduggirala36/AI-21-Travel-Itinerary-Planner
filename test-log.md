# Test Log — AI-21 Travel Itinerary Planner

Run each test after configuring a working Groq API key. Record the actual result and date. Do not mark a test PASS unless you ran it.

| # | Test input / scenario | Expected result | Actual result | Pass/Fail |
|---|---|---|---|---|
| 1 | Chennai, 1 day, beach interest | Only matching CSV attractions are considered | Not run | Not run |
| 2 | Bengaluru, 2 days, gardens and parks | Day-wise plan uses filtered dataset IDs | Not run | Not run |
| 3 | Hyderabad, 3 days, budget ₹500 | Entry-fee total does not exceed budget | Not run | Not run |
| 4 | City with no matching interest | Clear no-results message | Not run | Not run |
| 5 | CSV missing a required column | Clear missing-column error | Not run | Not run |
| 6 | Empty CSV | Clear empty-file error | Not run | Not run |
| 7 | Attraction closed on selected weekday | Python rejects that schedule | Not run | Not run |
| 8 | AI returns a day above 8 visiting hours | Python rejects and requests regeneration | Not run | Not run |
| 9 | Invalid/unavailable Groq API key | Clear API error in the app | Not run | Not run |
| 10 | Normal valid trip | Itinerary displays and text download works | Not run | Not run |

## Prompt improvement and re-test
- Original prompt:
- One change made:
- Re-test scenario:
- Result before change:
- Result after change:
- Did the change help? Explain honestly:

## 17 Dec 2026 verification
See [actual regressions and live smoke check](verification-2026-12-17.md). The manual test cases above were not all run; the live UI opened, but itinerary generation failed because the key is missing.
