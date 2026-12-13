# BF application conditions in phone alerts

BF winnable, last-call and first-come alerts now show the Swedish application conditions from the detail page fetched that run. Simon approved display only on 13 December 2026. Each summary uses whole phrases up to 240 UTF-8 bytes and points to the listing for full application and contract terms.

Examples from the saved pages:

- Youth: “Anmälningsvillkor: Lägsta tillåtna ålder: 18 år · Högsta tillåtna ålder: 25 år · Lägsta årsinkomst: 285000 kronor · Max antal hushållsmedlemmar: 2. Alla villkor i annonsen.”
- Student: “Anmälningsvillkor: Studentvillkor. Alla villkor i annonsen.”
- Bostad snabbt: “Anmälningsvillkor: Max antal hushållsmedlemmar: 5. Alla villkor i annonsen.”

Missing or unrecognized conditions give “Alla villkor i annonsen.” Review found a near-limit payload where adding Swedish text cut the queue date and deadline. A regression now checks the encoded request. If the summary would exceed the 2,000-byte limit, the sender uses the original body and clickable listing URL.

[Initial failing tests](evidence/bf-alert-conditions-red.txt) · [Full check](evidence/bf-alert-conditions-check.txt). Fixture-based verification only. Simon approved the feature branch push on 13 December. Live delivery remains unverified.
