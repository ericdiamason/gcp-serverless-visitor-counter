# GCP serverless visitor counter

A small full-stack service on Google Cloud, built to show how the pieces fit together and where the permissions go.
A static page on Firebase Hosting calls a Python API on Cloud Run, which increments one document in Firestore.

![Architecture](docs/architecture.svg)

Live demo: https://counter.ericdiamason.tech/

## What is in the repository

| Path | What it is |
| --- | --- |
| `app/` | Flask API on gunicorn, packaged as a non-root container (`Dockerfile`). |
| `frontend/` | The static page. Script and styles are separate files so a strict content security policy can be used. |
| `firebase.json` | Hosting configuration: the `/api` rewrite to Cloud Run and the security headers. |
| `tests/` | Unit tests for the API, using an in-memory stand-in for Firestore. |
| `docs/architecture.svg` | The diagram above. |

## How a request flows

1. The browser loads the page from Firebase Hosting (global CDN, managed certificate, custom subdomain).
2. The page calls `/api` on the same name. Hosting rewrites that path to the Cloud Run service, so the browser sees one HTTPS origin and no cross-origin rules are needed.
3. Cloud Run runs the API as a dedicated service account. One atomic Firestore write creates or increments the counter document, then the API reads it back.
4. Responses carry `Cache-Control: no-store`, so the CDN never serves a stale count.

## Identity and permissions

| Identity | Role | Why |
| --- | --- | --- |
| `visitor-counter-sa` (Cloud Run runtime) | `roles/datastore.user` | Read and write Firestore data. No administrative rights. |

The role is bound at project level. Scoping it to the single database with an IAM condition is the next tightening step.

A source deploy (`gcloud run deploy --source`) runs a build, and the build identities need their own permissions. In the original run the deploy needed several grants before it succeeded:

| Identity | Roles granted |
| --- | --- |
| Legacy Cloud Build service account | `run.admin`, `iam.serviceAccountUser`, `artifactregistry.writer`, `logging.logWriter` |
| Default Compute Engine service account | `storage.admin`, `cloudbuild.builds.builder`, `artifactregistry.writer`, `logging.logWriter` |

`storage.admin` on the Compute Engine account is broader than a source build needs. It is listed under hardening below. On a fresh project, read the build log first: it names the identity and the missing permission.

## Deploy

Set your own values. Nothing in this repository contains a project ID.

```bash
export PROJECT_ID="<your-project-id>"
export REGION="us-central1"
gcloud config set project "$PROJECT_ID"

gcloud services enable run.googleapis.com firestore.googleapis.com \
  cloudbuild.googleapis.com artifactregistry.googleapis.com

gcloud firestore databases create --location="$REGION" --type=firestore-native

gcloud iam service-accounts create visitor-counter-sa \
  --display-name="Visitor counter runtime"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:visitor-counter-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/datastore.user"

gcloud run deploy visitor-counter-service --source app --region "$REGION" \
  --service-account="visitor-counter-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --allow-unauthenticated --max-instances=2
```

If the source build fails on permissions, read the build log and grant the named role to the named identity (see the table above).

Then publish the frontend (needs the Firebase CLI and a Firebase project linked to the same Google Cloud project).
The default Hosting site is named after the project ID, and that name appears in public DNS records. Create a site with a neutral name instead and set it as `site` in `firebase.json`:

```bash
firebase hosting:sites:create <neutral-site-name>
firebase use "$PROJECT_ID"
firebase deploy --only hosting
```

Add a custom subdomain under Hosting in the Firebase console and create the DNS records it asks for. The certificate is issued and renewed by Hosting.

## Tests

```bash
pip install Flask==3.0.3
python3 -I tests/test_app.py
```

## Cost design

Cloud Run scales to zero and is capped at two instances. Firestore and Hosting are used within their no-cost quotas. A first version put a global external load balancer and Cloud CDN in front of the service. Its forwarding rule bills by the hour even with no traffic, so that layer was removed and replaced with Hosting, which provides the CDN and certificate without an hourly charge.

## Hardening backlog

- Scope `roles/datastore.user` to the one database with an IAM condition.
- Replace `roles/storage.admin` on the default Compute Engine account with a narrower role, or use a dedicated build service account.
- Add alerting on the error rate and on request counts approaching the free quotas.
- Rate-limit the public endpoint if traffic ever warrants it.

## Licence

MIT
