# Hosting

The Dockerfile builds the frontend in a Node stage and copies the result into a Python image with
Chromium (for PDF export). The container runs `uvicorn fzulg.api:app` on `$PORT`.

## Runtime configuration (Cloud Run)

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Model access. Mounted from Secret Manager (`fzulg-demo-anthropic`); never in code, image or browser. |
| `FIREBASE_WEB_CONFIG` | The Firebase web app's JSON configuration, served to the browser at `/auth/config`. |
| `FZULG_ALLOWED_EMAILS` | Comma-separated allowlist of reviewer emails. |

On Cloud Run, sign-in is always required: every `/api` route verifies the Firebase ID token and
checks the email against the allowlist. Add the deployed hostname to Firebase Auth's authorized domains.
To test the sign-in flow locally, set `FZULG_REQUIRE_AUTH=1`.

## Continuous deployment

Pushes to `main` run `.github/workflows/deploy.yml`:

1. Build and lint the frontend, then run the test suite.
2. Authenticate to Google Cloud with GitHub OIDC (workload identity federation). No stored keys; trust is
   limited to push events on `main` of this repository.
3. Deploy a new revision with no traffic. Check that it serves `/auth/config` and rejects an anonymous
   `POST /api/draft` (401). Only then move 100% of traffic to it.

Repository variables: `FZULG_GCP_PROJECT`, `FZULG_WIF_PROVIDER`, `FZULG_GCP_DEPLOYER`. The workflow only
replaces the container image; the service's environment variables and secret mounts stay as configured.
