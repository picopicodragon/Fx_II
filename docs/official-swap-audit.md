# Official swap source audit (staging only)

Source: https://www.rakuten-sec.co.jp/web/fx/RateData/SwapData.dat
The 2026-11-30 browser audit showed that the official MT4 page reads this tab-separated file. The four IDs are USDJPY 1, MXNJPY 44, AUDJPY 4, AUDUSD 13. The two amount columns are SELL then BUY, native quote currency per 10,000 units. The first timestamp's timezone is treated as JST provisionally; it is distinct from the page display timestamp. Header flag zero is accepted provisionally.

This branch is NOT approved for production or automated execution. It preserves MT4 raw evidence, displays public estimates separately, and blocks new automated demo/paper/comparison entries when carry is under audit. Existing price/candle observation and history are preserved. No change to lot/risk limits, EA, API model, or the carry-ranking coefficient. The official amount is not yet proven to be an ordinary day amount and is not multiplied by holding days or used as realized settlement.

A one-off public data check: python -m fxii.official_swap (read-only; requires a fresh MT4 demo feed). The scheduled poll is disabled by default; FXII_OFFICIAL_SWAP_POLL=1 is only for controlled testing after the source usage terms are confirmed. At most one attempt per 15 minutes; the cache expires after 30 minutes; same-day data only, fail closed. No external request on dashboard refresh. Unverified and missing data do not fall back to raw swap for automated entries. Actual rollover settlement reconciliation and calendar/day-basis verification remain necessary before a production integration.

Tests: python -m pytest -q tests/test_official_swap.py, then python -m pytest -q. Run in an isolated checkout with no live application startup or secrets.

## Permission and settlement evidence update

The Rakuten Securities support site links to https://corp.rakuten.co.jp/copyright/ (2018-08-23), whose policy requires express permission for collection/extraction tools. Do not enable polling or run the direct-fetch CLI without that permission. A second explicit operator attestation, FXII_OFFICIAL_SWAP_PERMISSION, is now required; keep both flags unset/0 pending written approval. Previously captured evidence is retained locally, not republished. The flags are not permission themselves.

Rakuten MT4's commission page explains signed receipt/payment rounding (JPY floor; non-JPY floor to two native decimal places followed by conversion at the broker's closing bid/ask and JPY floor). settlement_audit.settlement_scenario is an isolated calculation; its basis and day count must be independently established, and its result is never realized settlement.

Read-only local capture: python -m fxii.settlement_audit --output NEW_DIRECTORY [--minutes 0..1440]. No HTTP, API, order submission, process startup, or production state changes. It records four pair feeds, one copy of account-wide balance adjustments, the balance, and broker clock evidence; raw account/ticket data remain in the local private output directory. Share only summary.json unless specifically redacted. No position or missing data is never interpreted as a zero actual swap. A new adjustment/change requires operator review; neither a balance change nor a comment alone proves settlement. The exports are magic-filtered and cannot rule out unrelated trades. No forced demo trade is part of this audit. Validate a real rollover against the broker's account history, including day basis, actual conversion rate, and unrelated cash movements, before allowing any auto-entry with carry.

Tests: python -m pytest -q tests/test_official_swap.py tests/test_settlement_audit.py

## Operator reference and non-dispatch candidate preview

Both MT4 property APIs returned identical values without errors on build 1492 (2026-11-30). Do not switch API or scale values to conceal mismatches. Local authenticated dashboard registration accepts all four pairs in native currency per 10,000 units, bound to the current Rakuten JPY demo account and JST date. No default rates are embedded, no external fetch or order action is called. The "unknown" basis shows price-only ranking and a separately labelled single displayed-amount scenario; unknown total swap is null, never zero. The optional "assume_daily" basis explicitly models N separate identical one-day credits, with lot-level rounding each time; it is not a verified rollover calendar. Existing candidate risk/provenance checks are reused, but the result is separate from automatic entry ranking and cannot submit. The auto-entry guard remains intact. Real rollover settlement evidence and explicit operational approval are still required before changing dispatch policy.
