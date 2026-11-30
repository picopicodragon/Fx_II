# Official swap source audit (staging only)

Source: https://www.rakuten-sec.co.jp/web/fx/RateData/SwapData.dat
The 2026-11-30 browser audit showed that the official MT4 page reads this tab-separated file. The four IDs are USDJPY 1, MXNJPY 44, AUDJPY 4, AUDUSD 13. The two amount columns are SELL then BUY, native quote currency per 10,000 units. The first timestamp's timezone is treated as JST provisionally; it is distinct from the page display timestamp. Header flag zero is accepted provisionally.

This branch is NOT approved for production or automated execution. It preserves MT4 raw evidence, displays public estimates separately, and blocks new automated demo/paper/comparison entries when carry is under audit. Existing price/candle observation and history are preserved. No change to lot/risk limits, EA, API model, or the carry-ranking coefficient. The official amount is not yet proven to be an ordinary day amount and is not multiplied by holding days or used as realized settlement.

A one-off public data check: python -m fxii.official_swap (read-only; requires a fresh MT4 demo feed). The scheduled poll is disabled by default; FXII_OFFICIAL_SWAP_POLL=1 is only for controlled testing after the source usage terms are confirmed. At most one attempt per 15 minutes; the cache expires after 30 minutes; same-day data only, fail closed. No external request on dashboard refresh. Unverified and missing data do not fall back to raw swap for automated entries. Actual rollover settlement reconciliation and calendar/day-basis verification remain necessary before a production integration.

Tests: python -m pytest -q tests/test_official_swap.py, then python -m pytest -q. Run in an isolated checkout with no live application startup or secrets.
