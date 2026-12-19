# Agent workflows

This repository runs checks for the Agent. The sibling frontend and evaluation repositories maintain their own dependency locks and workflows.

| Workflow | Trigger | Checks or actions |
|---|---|---|
| [ci.yml](workflows/ci.yml) | Push to `dev`, `staging`, `master`, or PR to `dev` or `master` | Ruff, changed-file formatting, scoped mypy, deterministic pytest with coverage, and isolated pipeline API tests |
| [secret-scan.yml](workflows/secret-scan.yml) | Same branches as CI | Scans added lines for credential literals |
| [config-validation.yml](workflows/config-validation.yml) | Deployment configuration changes | Validates staging and production Compose, the three backend environments, vault templates, and model names |
| [deploy.yml](workflows/deploy.yml) | Manual dispatch | Deploys a prebuilt Agent image over SSH to the selected environment |

The backend CI dependency group is exported from `backend/uv.lock`. The Rust extension is consumed as a published wheel. The development database lives in an external checkout, so the hosted configuration check skips its Compose include.

## Backend releases

Build images locally using `deploy/scripts/build_push_backend_image.sh`. The [deployment guide](../deploy/README.md) covers offline releases and target directories. The static application is built separately in `LinguaSeeker_frontend`.

Configure the GitHub environment for each target with `BACKEND_HOST`, `BACKEND_USER` and `BACKEND_SSH_KEY`. Restrict the deploy account and protect production with reviewers. Prepare a dedicated server checkout under `DEPLOY_ROOT` (default `/opt/lingua-seeker`). Create `deploy/backend/<environment>/.env` and `deploy/backend/config/vault/<environment>.yaml` from the corresponding examples on the host. Keep local secrets outside Git. For private images, authenticate the deploy account to the registry beforehand.

For a manual deployment, select `environment` and the reviewed `image_tag`. Staging uses `dev` and production uses `master`. The workflow replaces tracked files in the deployment checkout, migrates legacy production paths where needed, checks for the local configuration, pulls the image, recreates services and runs database migrations. Verify service health after deployment.
