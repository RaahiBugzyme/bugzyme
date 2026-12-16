# MaiBee CPU release reconciliation — 2026-12-15

Historical CPU-only review. The Cloudflare implementation and current release
status are documented in CLOUD_RELEASE_REPORT.md. GitHub authentication was later
verified as RaahiBugzyme with ADMIN/push access; the earlier access blocker below
has been resolved. The cloud build/settings supersede the CPU-only deployment
recommendation; local CPU mode and its tests remain available.

## Release status and source of configuration

Prepared locally for review only. No merge, push, deployment, migration or Neon
connection was performed. Changes remain uncommitted: this clone has no configured
Git author identity. No identity was invented. A previous push dry-run returned
HTTP 403 for the authenticated GitHub identity Bugzyme; publishing needs repository
write access, independently of deployment approval.

Production configuration was verified in the Render dashboard by the operator and
provided in this conversation. This workspace has no authenticated Render API or
dashboard session, so this is operator-verified, not independently API-verified:

| Setting | Production baseline |
| --- | --- |
| Workspace / project | Raahi_Bugzyme / MaiBee |
| Service / environment | MaibeeWE / Production |
| Service ID | srv-dcgdtgrl550s73epjgrg |
| Repository | https://github.com/RaahiBugzyme/bugzyme |
| Branch | main |
| Root Directory | bugzyme-backend |
| Runtime / region | Python 3 / Singapore |
| Instance | Free, 512 MiB RAM |
| Reported previous commit | 638a3e0 |
| Existing start | uvicorn app.main:app --host 0.0.0.0 --port $PORT |

## Three-way comparison and decisions

Fetched production main is 638a3e0f8789383af9fbdcc00a5a03c6af074f4a.
Fetched backend is 45711748bc99a439e7cd76058a7d6da56af1e7a0, 29 commits
ahead of main. Main is its ancestor, but backend changes repository layout.
Comparing main:bugzyme-backend with backend's root yields 127 changed/added files.

The first candidate, release/maibee-cpu-20261215 in ../.deploy-maibee, was
based on backend before the live production branch was supplied. It preserves the
backend-root layout and is NOT the production release. It remains available for
comparison; nothing was discarded or published.

The final release is release/maibee-cpu-production-20261215 in this worktree,
created directly from origin/main. Its deployed application remains under
bugzyme-backend. Root app/, root requirements.txt, frontend, and schema migrations
remain exactly as in production main.

| Newer backend change | Production reconciliation |
| --- | --- |
| bc6f061 lazy/optional local AI and text-memory fallback | Adapted app/ai/memory.py and its regression tests. CPU device and a shared initialization lock added. |
| backend defaults ENABLE_HEAVY_AI to false | Intentional conflict resolution: production defaults to true, preserving embeddings and reranking. Explicit false selects upstream's reduced semantic functionality. |
| 2b13ca5 / cb4f914 separated backend/frontend branches and root directories | Not imported. Would conflict with confirmed main / bugzyme-backend deployment and could remove frontend assets. |
| 819d029 Matching V3 restoration | Identified but deferred from this CPU release. Changes 14 files and model/provider/repository behavior; needs its own parity and integration review. Production matching engine remains unchanged. |
| ffef842 request/body/database pool hardening; accc427 readiness/request context | Identified but deferred to a separate security integration release. Broad main/database behavior needs PostgreSQL and API tests. Existing production safeguards are retained. |
| Isolated CI, frontend contracts, restored standalone ML tree and test cleanup | Deferred with matching/integration work; backend-root CI paths cannot be copied into the monorepo unchanged. |
| Face/OCR verification and Resend/Brevo email fallbacks | Deferred. Introduce dependencies, provider configuration and verification/delivery behavior unrelated to CPU packaging. |
| Couple games, safety cleanup and English prompts | Deferred. Require models/schemas/routes and migration d4c8a1f6b2e7; importing without an approved schema rollout is unsafe. |

This is a scoped CPU release, not a claim that all 29 newer backend commits are
integrated. Do not merge backend wholesale into main to deliver this optimization.

## Exact release files

Modified:

- bugzyme-backend/requirements.txt: retain torch version 2.14.1, select official
  2.14.1+cpu wheels for Linux/Windows, preserve macOS native distribution, constrain
  Transformers to SentenceTransformers 6.1's supported 5.x family. No dependency
  downgrade. Existing NumPy/pandas and other production pins retained.
- bugzyme-backend/app/ai/memory.py: lazy imports, serialized CPU model initialization,
  same embedding/reranker identifiers and 384-dimensional embeddings. Adapt newer
  upstream text search/ranking fallback and failed-model handling. Enabled semantic
  AI remains the default. User scope and provider-text sanitization are retained.
- bugzyme-backend/render.yaml: optimized build/start and Python/thread settings;
  main/root directory, manual deployment and migration restrictions retained.
- bugzyme-backend/test_render_config.py: verify production layout and CPU settings.

Added:

- bugzyme-backend/test_ai_memory_lazy_loading.py: adapted upstream regression tests;
  its database integration case was NOT executed without disposable PostgreSQL.
- bugzyme-backend/scripts/check_cpu_runtime.py: reject NVIDIA/Triton and CUDA/ROCm
  Torch builds; exercise Torch/NumPy/SciPy/ST/Transformers imports and numeric ABI.
- bugzyme-backend/scripts/test_cpu_loading.py: offline tests of real loader function
  code, disabled mode, enabled-by-default behavior, concurrent initialization and retry.
- bugzyme-backend/scripts/profile_cpu_memory.py: separate startup/inference process
  measurements. Uses an inert localhost database target and prohibits connections.
- bugzyme-backend/scripts/check_release_security.py: offline auth/CORS/consent/rate
  limit/redaction checks with database connections and schema creation prohibited.
- CPU_RELEASE_REPORT.md: this report.

No .env file, credentials, production data or model binaries are included.

## Validation

Local runtime: Windows x64, Python 3.11.9 in ../.tmp-cpu-audit. Render is configured
for Python 3.13.5; local Windows execution is not Linux/Render execution.

| Check | Result |
| --- | --- |
| Production matching suite, including golden predictions and byte-hash baselines | 373 passed, 1 skipped (optional live Gemini), 1201 warnings: upstream AnyIO/sklearn warnings |
| Offline lazy/CPU/concurrent initialization/retry tests | 4 passed |
| Render blueprint security/layout tests | 6 passed |
| Migration-target safety unit tests, fake connections only | 13 passed |
| Migration graph structure tests, no migrations executed | 4 passed |
| Security smoke | Passed: /health, missing/malformed bearer rejection, production wildcard CORS rejection, provider consent and revocation, AI rate limit, redaction; no DB/DDL |
| pip check | No broken requirements |
| CPU runtime/ABI guard | Passed; no NVIDIA or Triton packages, CUDA/ROCm disabled |
| Clean Linux CPython 3.13 wheel resolution | 104 packages resolved, official torch-2.14.1+cpu-cp313-cp313-manylinux_2_28_x86_64 wheel, no NVIDIA/Triton packages. This is a cross-platform resolver check, not a Linux installation/runtime test. Windows-host marker evaluation omits uvloop; checked separately. |
| Linux-only uvloop dependency | uvloop 0.22.1 CPython 3.13 manylinux x86_64 wheel resolved separately; no runtime installation on Windows |
| Python compilation of changed code/scripts/tests | Passed |
| Unchanged production security/matching/schema source comparison | main.py, models.py, database.py, provider_controls.py, matching package and Alembic equal origin/main |
| Full API/PostgreSQL regression suite | Not run: no approved disposable PostgreSQL instance; production test safety guards retained |
| Full vulnerability/advisory audit | Not performed; security smoke is not a comprehensive penetration or dependency-vulnerability audit |

Installed numerical/ML versions: torch 2.14.1+cpu, sentence-transformers 6.1.0,
transformers 5.24.1, numpy 2.4.6, scipy 1.17.1, scikit-learn 1.9.1, pandas 2.3.3.
No API keys were needed for these local tests. No live AI provider requests were sent.

Resolver evidence is stored outside the release at
../.tmp-cpu-audit/production-linux-resolution.json (pip report). The report's
environment block describes the Windows host; wheel platform/Python flags selected
the Linux CPython 3.13 distributions. This does not validate every Linux environment
marker or ABI at runtime.

The earlier backend-root candidate had 371 passes, one skip and two hash failures.
Git blob checks proved every original hash matched committed upstream; Windows CRLF
checkout conversion caused both failures. The production worktree was checked out
with LF and all production baseline tests pass without editing baselines.

## Memory and free-instance limits

Measured in separate fresh processes; model inference uses cached public Hugging
Face weights offline. Startup uses the full-functionality ENABLE_HEAVY_AI=true
setting, with no Torch import until first semantic request.

| Checkpoint | Local RSS MiB |
| --- | ---: |
| Startup + /health, final production flag configuration | 118.70 |
| Startup in inference worker | 118.71 |
| Embedding model loaded | 1205.45 |
| Embedding inference, 384 dimensions verified | 1210.05 |
| Embedding plus reranker loaded | 1305.37 |
| Reranker inference, score returned | 1306.90 |

Peak sampled Windows private commit was 1305.66 MiB. These are Windows Python 3.11
measurements, not Linux cgroup peaks; memory varies with allocator, cache and load.
The exact Linux peak and concurrent-request behavior still require a memory-limited
Linux staging run on Python 3.13. Sampling at 10 ms may miss shorter spikes.

The 512 MiB instance is NOT approved for full embeddings/semantic memory/reranking.
CPU wheels solve the GPU dependency problem, not the model memory problem. Begin
full-functionality staging with at least 2 GiB and validate under realistic load;
this is an initial sizing recommendation, not a guaranteed bound.

Basic startup and health fit locally below 512 MiB. Authentication, profiles, chat,
matching and external-provider flows still require DB-backed/load tests to certify
free-tier reliability. An explicit ENABLE_HEAVY_AI=false uses text memory search and
similarity ranking in place of embedding/cross-encoder semantics. That changes AI
quality and is NOT the proposed full-functionality configuration. Text-memory
fallback currently scans a user's memories and itself requires growth/load review.
The deployment will not silently turn semantic AI off to fit the free plan.

## Exact recommended Render settings — apply only after approval

Existing service MaibeeWE, Singapore, repository RaahiBugzyme/bugzyme:

```text
Branch: main
Root Directory: bugzyme-backend
Runtime: Python 3
Health Check Path: /health
Auto Deploy: Disabled / manual
Pre-deploy Command: empty (no migrations)
PYTHON_VERSION=3.13.5
OMP_NUM_THREADS=1
MKL_NUM_THREADS=1
TOKENIZERS_PARALLELISM=false
ENABLE_HEAVY_AI=true
RAAHI_PRODUCTION_MIGRATIONS=disabled
```

Build command (runs relative to bugzyme-backend):

```sh
python -m pip install --no-cache-dir --only-binary=torch -r requirements.txt && python -m pip check && python scripts/check_cpu_runtime.py
```

Start command:

```sh
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
```

Preserve existing secure database, OAuth, provider, email, encryption and CORS
settings. Do not print their values or run migrations. Do not apply the complete
legacy multi-service render.yaml as a new Blueprint: its service names and frontend
paths/URLs are repository defaults, not verified live frontend configuration. The
dashboard service is MaibeeWE even though the legacy blueprint name is bugzyme-backend.

## Recommended merge and release sequence

1. Review the diff on release/maibee-cpu-production-20261215 against origin/main.
   Configure an authorized Git commit identity locally, then commit only the listed
   files. Do not carry over the backend-root candidate's Render configuration.
2. Restore authorized GitHub write access. Publish only this release branch and
   open a PR targeting main after publication is authorized. Do not force-push.
3. Run Python 3.13 Linux CPU build, no-GPU guard, isolated PostgreSQL/API/security
   suite and memory-limited inference/load tests in staging; establish realistic
   memory headroom. Resolve advisory scan results as a separate documented check.
4. Obtain approval for infrastructure sizing (or an explicitly accepted reduced-AI
   design). Retaining full semantics on the free instance is not supported by the
   measurements. A paid upgrade or separate company-controlled inference service
   is a separate approval and implementation decision.
5. After review and explicit merge approval, merge/squash the scoped release PR
   into main. The release has no schema changes and requires no database migration.
6. After separate deployment approval, apply the reviewed existing-service settings
   above, deploy the approved commit manually, and verify auth, matching, AI consent,
   memory/inference behavior and provider calls. Roll back to the previous approved
   commit if regressions occur; no database rollback should be needed for this patch.
7. Integrate the deferred backend hardening/V3 work through separate main-based PRs
   with their own migration/configuration reviews. Do not lose those commits or
   overwrite production monorepo assets with the backend-root tree.
