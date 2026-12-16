# MaiBee Cloudflare inference release — 2026-12-15

## Outcome

Release branch: `release/maibee-cpu-production-20261215`, based on production
`origin/main` at `638a3e0f8789383af9fbdcc00a5a03c6af074f4a`. Render remains configured
for `main`, root directory `bugzyme-backend`. The operator verified that dashboard
configuration. No main merge, Render deployment, Neon connection, migration,
subscription purchase or real AI inference request was performed.

GitHub CLI identity was verified through the authenticated API as `RaahiBugzyme`
(user ID 323925874), with ADMIN and push permissions on `RaahiBugzyme/bugzyme`.
Git fetch and push dry-run succeeded through that account's CLI credential helper.
The earlier `Bugzyme` credential-manager 403 is resolved when using that helper.
Any release commit uses the verified company's GitHub noreply identity, scoped to
that commit; no global Git identity or credential configuration is changed.

The initial deployment now pauses all AI with `AI_ENABLED=false` and
`AI_INFERENCE_MODE=disabled`. Cloudflare is prepared for a later opt-in activation.
The global pause blocks Groq, Cloudflare and Gemini, including already-created
clients, and prevents local model loading even if old keys/flags remain configured.
Five offline pause tests pass, including health/auth rejection and deterministic
preference parsing. Keys and semantic calibration are not needed to launch this
paused configuration. AI suggestions, extraction, semantic retrieval/reranking and
provider-generated preference interpretation will be unavailable while paused.
Deterministic matchmaking and rule-based preference parsing remain available.
The UI has no new global AI-pause banner; requests for AI features can return the
existing provider-unavailable response. Full database-backed user journeys were
not exercised against production or a disposable database.

Local CPU inference remains
available through the original model identifiers and the CPU-only dependency file.
Cloud-only builds do not install Torch, Transformers, SentenceTransformers, NVIDIA
libraries or Triton. Startup and cloud inference never import those model packages.

## Model and vector-space decisions

| Purpose | Provider / model | Configuration |
| --- | --- | --- |
| Embeddings | Cloudflare `@cf/baai/bge-small-en-v1.5` | 384 dimensions, explicit `cls` pooling, client L2 normalization |
| Reranking | Cloudflare `@cf/baai/bge-reranker-base` | Query plus contexts, scores remapped by response IDs to original input order |
| Generative AI | Existing Groq integration | `GROQ_MODEL`: allowlisted `openai/gpt-oss-120b` (default) or `openai/gpt-oss-20b`; no automatic model/provider upgrade |
| Optional local embeddings | SentenceTransformers multilingual MiniLM-L12-v2 | Original pretrained pooling/config, normalized 384-dimension vectors, CPU only |
| Optional local reranking | Original cross-encoder ms-marco-MiniLM-L-6-v2 identifier | CPU only |

The REST origin and models are fixed to Cloudflare's official API; callers cannot
supply an arbitrary URL. Account ID is validated as 32 hex characters. The token
is sent only in the Authorization header, with redirects and environment proxy
inheritance disabled.

Embedding profiles include provider model ID, operator revision/generation, pooling,
dimensions and normalization. Their hash keys result metadata and caches. Profile
comparison rejects different models, generations or pooling even at equal dimension.
Cloudflare's hosted ID does not expose an immutable weight commit: the revision
label is an operator deployment generation, not a guarantee of immutable hosted
weights. Recalibrate and advance the generation when changing model/pooling or when
provider behavior changes. Optional local model loaders accept explicit Hugging
Face revisions through `LOCAL_EMBEDDING_REVISION` and `LOCAL_RERANK_REVISION`.

Cloud vectors are never persisted in the existing unversioned `UserMemory.embedding`
column. Cloud retrieval embeds the query and user-scoped candidate texts together
in one profile. Local retrieval also recomputes candidate vectors rather than
trusting unversioned stored vectors. No legacy/cloud vector-distance comparison
occurs and switching modes requires no database migration. The legacy local write
path remains available; its unversioned vectors are not used for comparisons.

## Safety, cost and resource controls

- Existing compatibility scoring, main API, models, migration graph and database
  configuration are unchanged. Provider controls retain consent/rate limits and
  now add the global pause; the Gemini adapter preserves its deterministic parser.
- Existing explicit provider-processing consent is checked before every cloud
  operation, cache lookup and retry. Missing/revoked consent prevents external calls.
- Only bounded user-scoped memory texts and the query are sent. Full chats, profiles,
  partner records, identifiers and database connection strings are not submitted.
  Existing credential/government-ID redaction is supplemented by email/number
  redaction. This is not a general sensitive-information classifier: consent and
  data minimization remain necessary.
- No input/output/body logging or AI Gateway caching is configured. In-process
  caches contain vectors/scores under salted HMAC keys scoped to the user and model
  profile, with 5-minute TTL and 256-entry LRU capacity. Consent is rechecked even
  for cached results. Cached entries are not persisted and expire after revocation;
  consent checks prevent their reuse while revoked.
- Batches default to 8 (maximum 16); texts are capped at 1000 characters; retrieval
  considers the latest 100 user memories. Requests/responses are size bounded.
  This retrieval bound can reduce recall for older memories and needs product/load
  review before relying on a large history. It does not alter matchmaking scores.
- Two concurrent requests maximum; connect timeout 3 seconds, per-I/O timeout 8
  seconds, elapsed-time checks at 12 seconds across attempts/streaming. A final
  blocked I/O can run until its timeout after that check. Defaults allow 2 attempts,
  at most 3; transport/5xx failures retry with bounded backoff. No 429 retry storm.
- Three failed request operations open a 60-second circuit. HTTP 401/402/403/429
  block further uncached requests until operator intervention/restart. No paid
  gateway, upgrade, alternate billable model or local-model fallback is invoked.
- SQLite quota counters are atomic across threads/processes and survive ordinary
  application restarts while the file exists. Defaults: 200 HTTP attempts/day,
  100,000 serialized input characters/day, 10 attempts/minute. Retries count too.
  The file stores counters only, not texts, IDs, vectors or credentials.
- Render Free storage is ephemeral, so those counters do not survive all service
  replacements. Character/request counts are not exact Cloudflare Neuron accounting
  and cannot enforce an account-wide budget shared with other apps.
- `CLOUDFLARE_FREE_PLAN_CONFIRMED=true` is required before requests. It is an operator
  attestation, not an API-verified billing check. Company operators must confirm a
  Workers Free account with no paid plan/prepaid gateway. Cloudflare's free-plan
  hard cap is the billing boundary; a falsely attested already-paid account can
  still incur provider charges. The app has no subscription/billing modification code.
- `AI_REQUIRE_FREE_PROVIDERS=true` additionally requires Groq free-plan confirmation.
  Existing optional Gemini configuration is retained; its ownership/billing is a
  separate existing provider responsibility, not silently migrated here.
- Outages, missing credentials, quota exhaustion, denied consent, quality gates or
  invalid results fall back to deterministic user-scoped lexical memory search and
  similarity ordering. Core deterministic matchmaking remains unchanged. Semantic
  quality can decrease during fallback; the response is not claimed equivalent.

Cloudflare documents a 10,000-Neuron daily free allocation and refusal beyond the
Free plan cap. Expected provider spend is $0 only while genuinely using that free
plan. Local quota controls do not replace account verification. See the official
[pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) and
[data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/)
policies. Data residency and zero-retention exceptions require company review;
these API calls do not pin processing to Singapore.

## Quality gate and remaining live checks

`CLOUDFLARE_QUALITY_VALIDATED=false` is the safe template/default. It selects lexical
memory retrieval until a calibrated `CLOUDFLARE_MIN_SIMILARITY` is explicitly supplied
and quality validation is enabled. The old local 0.30 semantic threshold is not
reused for the BGE vectors. The flag is not enabled automatically by any script.

`scripts/calibrate_cloud_inference.py --live` sends only built-in synthetic English
and multilingual examples, never reads application data, and prints profile,
candidate threshold, recall, false-positive rate, reranking MRR and multilingual
scores. Its small synthetic set is a smoke/calibration aid, not a sufficient held-out
production evaluation. The selected embedding model is English-oriented, unlike
the original multilingual local model. Hindi/Tamil and other supported-language
quality must be accepted explicitly before rollout. Add representative synthetic
held-out examples rather than tuning and evaluating on the same small dataset.

No live calibration was executed: actual company Cloudflare credentials will be
configured separately by the operator. Availability, live response details, quotas,
semantic threshold and reranking accuracy remain AI-activation blockers, rather
than prerequisites for the initial paused release. Do not present
the default gated configuration as a completed full-semantic production rollout.

## Validation performed

| Check | Evidence |
| --- | --- |
| Cloud-only Windows environment | Fresh virtual environment; no heavy model packages; pip check passed |
| Matching regressions, Windows Python 3.11.9 | 373 passed, 1 optional live Gemini test skipped; no DB integration conftest loaded |
| Matching regressions, Linux Python 3.13.5 | 373 passed, 1 optional live Gemini test skipped; one upstream AnyIO deprecation warning |
| Cloud REST/security protocol | 16 offline tests: shapes, ID ordering, profile/pooling mismatch, finite vectors, scoped cache/expiry, consent, quotas, retries, circuits, redaction, free-plan guard |
| Memory integration | 7 offline tests: no cloud vector persistence, local/cloud provenance-safe recomputation, user scope, gates, deterministic outages, no heavy imports |
| CPU/local regression | CPU numerical guard passed; 5 loader/concurrency/retry/mode tests passed |
| Render configuration | 6 tests passed; confirmed main/root layout, manual deployment and no automatic migrations |
| Database/migration safety | 13 target guard + 4 migration-graph tests passed, fake/no connections |
| Security smoke | Auth rejection, production wildcard-CORS rejection, consent/revocation, AI rate limit, text redaction, startup without DB/DDL |
| Source comparison against production | Compatibility scoring, app/main.py, models.py, database.py and Alembic unchanged; Gemini preference adapter/provider controls add pause guards |
| Global pause, Windows | 5 tests passed: Groq/Cloudflare/Gemini blocked with synthetic keys, no heavy model imports, health/auth and parser preserved, reversible switch |
| Compilation | Changed Python modules and scripts compile |

Linux Python 3.13.5 cloud-only packages installed successfully, including uvloop.
That fresh Linux resolution tested NumPy 2.5.5, SciPy 1.18.1, sklearn 1.10.0 and
pandas 2.3.3. Windows tested NumPy 2.4.6, SciPy 1.17.1, sklearn 1.9.1 and pandas
2.3.3. Both satisfy the retained/explicit supported ranges and passed golden
matching regressions; the requirements do not freeze all transitive versions.
No NVIDIA/Torch/ST packages are installed in that environment. The real cgroup test
passed at `memory.max=536870912`, `memory.swap.max=0`, with no OOM/limit events:

| Linux probe checkpoint | RSS MiB |
| --- | ---: |
| API startup + health/auth rejection | 122.07 |
| NumPy/SciPy/sklearn/pandas loaded | 203.61 |
| Deterministic matching | 203.61 |
| Real HTTP/TLS client setup, no sockets opened | 205.04 |
| Synthetic mocked embedding batches | 207.15 |
| Synthetic mocked reranking, 100 candidates | 207.16 |

Sampled peak RSS: 207.16 MiB; kernel peak RSS: 205.71 MiB; reported cgroup memory
peak: 181.08 MiB. These metrics account shared pages differently; cgroup pages
already charged to a parent can reduce incremental cgroup usage. This is a passing
single-process synthetic smoke test, not a Render production-load guarantee.
There were zero external inference requests and zero database connections. The
previous local-model mode measured about 1.3 GiB and remains unsuitable for 512 MiB.

Full PostgreSQL/API concurrency tests, live synthetic inference quality, billing
verification, dependency advisory scanning and realistic Render-like traffic/storage
load are not certified by these offline checks. They remain required review work.

## Exact deployment configuration, pending approval

Existing service: MaibeeWE / srv-dcgdtgrl550s73epjgrg, Singapore.

```text
Repository: https://github.com/RaahiBugzyme/bugzyme
Branch: main
Root Directory: bugzyme-backend
Runtime: Python 3
PYTHON_VERSION=3.13.5
Health Check Path: /health
Auto Deploy: Disabled / manual
Pre-deploy Command: empty
AI_ENABLED=false
AI_INFERENCE_MODE=disabled
ENABLE_HEAVY_AI=false
OMP_NUM_THREADS=1
MKL_NUM_THREADS=1
TOKENIZERS_PARALLELISM=false
AI_REQUIRE_FREE_PROVIDERS=true
RAAHI_PRODUCTION_MIGRATIONS=disabled
```

Build:

```sh
python -m pip install --no-cache-dir -r requirements-cloud.txt && python -m pip check && python scripts/check_cloud_runtime.py
```

Start:

```sh
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
```

Cloud provider placeholders and limits are in `bugzyme-backend/.env.cloud.example`.
The real account ID/token belong only in company-controlled Render secrets. Preserve
existing database/auth/encryption/OAuth/CORS settings. Do not apply the entire legacy
multi-service Blueprint as a new project: its frontend names/URLs are not verified.

Later cloud activation requires `AI_ENABLED=true`, `AI_INFERENCE_MODE=cloudflare`,
verified company provider accounts/free plans, secrets and the quality checks below.
No cloud keys are necessary for the paused release.

For optional local mode, install `requirements.txt`, use `AI_ENABLED=true`, `AI_INFERENCE_MODE=local`
and `ENABLE_HEAVY_AI=true`, and run `scripts/check_cpu_runtime.py`. Size that service
separately; do not silently run local models on the 512 MiB plan.

## Changed files and review sequence

Runtime changes: `app/ai/cloud_inference.py`, `app/ai/memory.py`,
`app/ai/extraction.py`, `app/ai/provider_controls.py` and
`app/services/dating_ml_model/preference_interpreter.py` under `bugzyme-backend`.
Configuration: backend `requirements-base.txt`, `requirements-cloud.txt`,
`requirements.txt`, `render.yaml`, `.env.cloud.example` and its `.gitignore` exception.
Tests/diagnostics: backend `test_ai_memory_lazy_loading.py`, `test_render_config.py`,
and scripts `check_cpu_runtime.py`, `check_cloud_runtime.py`, `check_release_security.py`,
`test_cpu_loading.py`, `test_cloud_inference.py`, `test_cloud_memory.py`, `test_ai_pause.py`,
`profile_cpu_memory.py`, `profile_cloud_memory.py`, `calibrate_cloud_inference.py`.
Reports: this file and historical CPU_RELEASE_REPORT.md.

Use a scoped release PR targeting main, preserving its monorepo layout. The older
backend-root release candidate is not the production release. Do not merge backend
wholesale: its 29 newer commits include layout changes, Matching V3 behavior, email/
verification integrations, request/DB hardening and game schema migrations. Their
comparison/deferred decisions remain in CPU_RELEASE_REPORT.md.

Before any merge/deploy, review the release and its remaining database/load/advisory
test limits. Preserve existing security and database secrets. Before enabling AI,
verify provider free plans/ownership/privacy,
run live synthetic and held-out multilingual evaluation, select and record the
threshold/profile generation, and complete disposable PostgreSQL/load/advisory checks.
Merging main and deploying Render require explicit approval. No Neon migration is
needed for this vector-space strategy. Rollback uses the previous approved source
commit/settings; cloud mode introduces no persisted cloud vector format to reverse.

Official API references: [embedding model and pooling](https://developers.cloudflare.com/workers-ai/models/bge-small-en-v1.5/),
[reranker request and response schema](https://developers.cloudflare.com/workers-ai/models/bge-reranker-base/),
[Groq model availability](https://console.groq.com/docs/models).
