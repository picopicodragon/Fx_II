# Free AI research integration (2026-12-12)
Research-only candidate. Paid OpenAI ¥3000 and TimesFM ¥1000 remain unchanged.
Four optional adapters: Groq, Gemini, Cloudflare, OpenRouter. All default OFF.
Operator must verify free-only plan, model availability, provider terms for automated
financial research and data rights before setting FXII_<PROVIDER>_FREE_VERIFIED=1.
Never enable paid billing for these credentials. Model selection is fixed, no paid fallback.
Groq defaults to openai/gpt-oss-120b; Gemini and Cloudflare require explicit model,
daily/minute calls; Gemini also requires daily/minute tokens. Cloudflare requires
FXII_CLOUDFLARE_NEURONS_PER_CALL (conservative upper bound), account ID and model
family. OpenRouter requires :free model, explicit ROUTE and FAMILY, ZDR and no fallback.
Keys are user environment variables GROQ_API_KEY, GEMINI_API_KEY,
CLOUDFLARE_API_TOKEN, OPENROUTER_API_KEY. Never paste them into logs or GitHub.
FXII_FREE_MARKET_FEATURES_APPROVED=1 permits the narrow numeric feature whitelist
only after confirming upstream rights. FXII_FREE_TRAINING_APPROVED=1 separately
permits approved derived training statistics. Polymarket, news text, account IDs,
positions, keys and holdout/forward results excluded. Gemini free data may be used
for product improvement. Approvals are not a substitute for actual permissions.
Rolling 24h and 60s caps, atomic reservations, failed calls retain reservations,
input digest dedup, no credential redirects, HTTP circuit breaker. Units are
conservative estimates, not invoices or verified provider-side consumption.
Research worker consumes recent samples, independent hypotheses and early review;
retained hypotheses enter existing prospective lab gates, never execution.
Model direction outcomes are matched against existing one-hour observations.
UI: AI統合管理; authenticated GET /api/ai-multiprovider.
Pending: live API tests, full provider quota reconciliation, matched paid/free
ensembles, weighted selection, strategy-level ablation and all requested charts.
No automatic model promotion or execution change.
