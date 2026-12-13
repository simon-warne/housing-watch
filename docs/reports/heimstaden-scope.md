# Heimstaden listing scope and setup messages

Approved by Simon on 13 December 2026. Older pages use the explicit district. On newer pages either the area prefix or city can establish scope, including Märsta and Tumba. Unknown or conflicting geography raises a listing-specific error. IDs must be non-empty and unique nationwide. Stockholm listings retain strict ID format checks. The district setup note now names config.yaml.

Offline verification compared the complete sorted listing IDs before and after the change. All 20 November IDs and all 22 December IDs matched. Ten regression cases initially failed. Review found one more case involving whitespace in a municipality name, reproduced before fixing. The full local check passed with 1,042 tests.

Live verification is pending merge and a scheduled Heimstaden run. A previously unseen place with no recognised area prefix or city will need classification.
