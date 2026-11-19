# Local setup and dummy-credential test

This guide installs the app on Windows and checks that it runs with **fake** Google and GitHub values. It does not deploy to Cloud Run and it does not score a repository.

Checked on this machine before writing the guide:

- `python` is Python 3.12.10. That meets `requires-python` in `pyproject.toml`.
- `py -3` is Python 3.14.5. Do not use that interpreter for this repo.
- `uv` was not installed, and there was no `.venv`.
- `fastapi`, `uvicorn`, `firebase_admin`, and `pydantic_settings` were not installed.
- Docker and the Google Cloud SDK were installed. Neither is required for the steps below.
- A filled-in `.env` may already exist. These steps do not print it. `.env` is gitignored.

## What dummy credentials can do

The process starts without calling Firebase or Vertex. `app/main.py` only registers metrics on startup. With the fake `.env` below, these succeed:

- `uv run pytest`
- `GET /health`
- `GET /metrics`
- `GET /rubrics`

`POST /analyze` creates a Firestore job (`app/jobs.py` through `app/firebase_app.py`). A fake private key fails at that write. A real Firebase service account, Vertex access, and `GITHUB_TOKEN` are required before a job can be scored.

`python -m app` reads `PORT` from the **process** environment and defaults to `8080` (`app/__main__.py`). Values in `.env` are loaded into settings, not into that process environment. Set `PORT` in the shell before starting the server.

## 1. Install uv and dependencies

From a new PowerShell window:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Close that window and open a new one so `uv` is on `PATH`. Confirm:

```powershell
uv --version
python --version
```

`python --version` should report 3.12.x. From the repo root (`github-analyser-hackathon`):

```powershell
cd C:\Users\Nxtwave\github-analyser-hackathon
uv python pin 3.12
uv sync
```

`uv python pin` writes `.python-version`, which is gitignored. `uv sync` creates `.venv` and installs runtime and dev dependencies, including pytest.

## 2. Swap in dummy credentials

Leave the current `.env` contents intact by copying them aside first. If `.env` is missing, skip the copy and create the file in the next step.

```powershell
Copy-Item .env .env.real
```

Replace `.env` with the block below. These values are not real secrets.

```powershell
@'
PORT=8000
HOST=0.0.0.0

FIREBASE_PROJECT_ID=dummy-firebase-project
FIREBASE_PRIVATE_KEY_ID=dummy-key-id
FIREBASE_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\nMIIEdummyLocalTestKeyOnlyNotARealKey\n-----END PRIVATE KEY-----\n"
FIREBASE_CLIENT_EMAIL=firebase-adminsdk@dummy-firebase-project.iam.gserviceaccount.com
FIREBASE_CLIENT_ID=000000000000000000000
FIREBASE_DATABASE_URL=https://dummy-firebase-project.firebaseio.com
FIREBASE_WEB_API_KEY=dummy-web-api-key

FIRESTORE_COLLECTION_JOBS=githubanalysis_jobs

GOOGLE_CLOUD_PROJECT=dummy-gcp-project
GOOGLE_CLOUD_LOCATION=us-central1
GEMINI_MODEL=gemini-2.5-flash
VERTEX_ENABLED=false

GITHUB_TOKEN=ghp_dummy_local_only
'@ | Set-Content -Encoding utf8 .env
```

Do not commit `.env` or `.env.real`.

## 3. Run the unit tests

Tests stub cloud calls. They do not need a live Firebase project.

```powershell
uv run pytest
```

A passing run ends with no failures. That is the offline check that the checkout works.

## 4. Smoke-test the API

In one terminal:

```powershell
$env:PORT = "8000"
$env:HOST = "0.0.0.0"
uv run python -m app
```

Leave that process running. In a second terminal, from any directory:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/metrics
Invoke-RestMethod http://127.0.0.1:8000/rubrics
```

Expect `/health` to look like this when `VERTEX_ENABLED=false` and `CLOUD_RUN_JOB_NAME` is unset:

```json
{
  "status": "ok",
  "llm_enabled": false,
  "version": "0.1.0",
  "worker_mode": "inline"
}
```

`/metrics` returns the metric catalogue. `/rubrics` returns the default rubric list and `max_total_score`.

## 5. Analyze request (expected to fail)

With the dummy private key, job creation cannot reach Firestore. This call is here so you can see that boundary. It should **not** return a `job_id`.

```powershell
$body = @{
  github_url = "https://github.com/octocat/Hello-World"
  context = @{
    provided_context = "A tiny public hello-world repository used only to exercise the local API."
  }
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/analyze -ContentType "application/json" -Body $body
```

Expect a failure, usually HTTP 500, from Firebase or credential parsing. Stop the server with Ctrl+C after you have seen it.

A scored analysis needs the real `.env` restored: a Firebase service account that can write Firestore, Vertex enabled for the LLM metrics, and a real `GITHUB_TOKEN`.

## 6. Restore the previous environment

```powershell
Copy-Item .env.real .env -Force
Remove-Item .env.real
```

Skip this if you had no `.env` before step 2 and you want to keep the dummy file for local smoke tests.
