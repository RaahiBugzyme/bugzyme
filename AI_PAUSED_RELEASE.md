# MaiBee temporary AI-paused release — 2026-12-16

The deployment candidate is on `release/maibee-cpu-production-20261215`, based
on the production `main` layout. It is not deployed. Render watches `main`, so
local changes alone cannot fix the live service. No failed Render log was
available: the exact current build/startup failure remains unverified.

The original CUDA dependency installation and local model memory footprint are
addressed by the lightweight dependency build below. Setting an environment flag
alone on the old build does not remove its installed CUDA/PyTorch packages.

Configure the existing MaibeeWE service only after release approval:

```text
Branch: main
Root Directory: bugzyme-backend
PYTHON_VERSION=3.13.5
AI_ENABLED=false
AI_INFERENCE_MODE=disabled
ENABLE_HEAVY_AI=false
OMP_NUM_THREADS=1
MKL_NUM_THREADS=1
TOKENIZERS_PARALLELISM=false
RAAHI_PRODUCTION_MIGRATIONS=disabled
Health Check Path: /health
Auto Deploy: Disabled
Pre-deploy Command: empty
```

Build command:

```sh
python -m pip install --no-cache-dir -r requirements-cloud.txt && python -m pip check && python scripts/check_cloud_runtime.py
```

Start command:

```sh
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
```

Preserve the existing company database, auth, OAuth, email, encryption and CORS
secrets/configuration. No database migration is introduced. Do not sync the entire
legacy Blueprint: its service names and frontend URLs are not live-verified.
When approved, merge the scoped release PR into main, apply these settings to
MaibeeWE, and manually deploy the approved commit with the build cache cleared.
Check the deployed commit, build log, `/health`, authentication, login, profiles,
matching and chat. Database-backed journeys remain untested locally. Roll back
to the prior approved commit/settings if checks fail.

AI pause blocks Groq, Cloudflare and Gemini provider calls and local model loading,
even when keys are already set. Embeddings, neural reranking, AI suggestions,
automatic memory extraction and generated preference interpretation are paused.
Deterministic matching and rule-based preference parsing remain. Existing AI
endpoints may return provider-unavailable errors; no new frontend pause banner
was added. Database/email/OAuth issues are independent and still require valid
configuration. No AI keys are required for the paused deployment.

Validation: five new offline pause tests, 16 cloud protocol tests, seven memory
tests, five local-loader tests, six Render configuration tests, dependency check
and security smoke passed. See CLOUD_RELEASE_REPORT.md for earlier Linux cgroup
validation (512 MiB limit, no swap; about 122 MiB startup / 207 MiB with scientific
stack and mocked cloud inference). That measurement predates the pause guards and
is a synthetic smoke result, not a production-load guarantee.

Cloud activation is separate: verify account ownership/free plans, configure
company secrets, complete multilingual calibration and threshold acceptance, then
set `AI_ENABLED=true` and `AI_INFERENCE_MODE=cloudflare`. Do not enable local
models on the 512 MiB instance. No main merge, Render deployment, Neon connection
or subscription purchase was performed during release preparation.
