# Piazza discussion app

## 1. Short description

Piazza is a discussion platform where registered users publish posts by topic, react and comment. Expired posts remain readable but accept no further interactions.

## 2. Technologies used

Python and FastAPI, Pydantic, SQLAlchemy and SQLite, JWT bearer authentication, pytest and FastAPI `TestClient`, Docker and Docker Hub, Google Cloud and Kubernetes.

## 3. Prerequisites

- Python 3.13, pip and `venv` (check with `python --version`)
- Git and a GitHub account
- A `.env` file created from `.env.example`, with your own `SECRET_KEY`
- To containerise: Docker Desktop (`docker --version`) and a Docker Hub account
- To deploy on Google Kubernetes Engine: a Google Cloud project with billing and the Kubernetes Engine API enabled, the `gcloud` CLI signed in, and `kubectl` with the GKE auth plugin

## 4. Project file structure

```text
piazza/
├── app/
│   ├── routers/        auth.py, posts.py, interactions.py, topics.py
│   ├── config.py       settings read from the environment
│   ├── database.py     database engine and session
│   ├── main.py         app start-up
│   ├── models.py       database tables
│   ├── schemas.py      request and response validation
│   ├── security.py     password hashing and JWT
│   ├── services.py     business rules
│   └── (other helpers: constants, deps, docs, seed, utils)
├── tests/              unit and API tests
├── deploy/deploy.sh    replaces the container on the VM
├── .github/workflows/  CI/CD pipeline
├── Dockerfile
├── .dockerignore
├── .env.example
├── requirements.txt
├── db_setup.sql        schema documentation
├── development-log.md
└── README.md
```

## 5. Install dependencies

```
python -m venv .venv
.venv\Scripts\activate          # Linux or macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
```

## 6. Create the database tables

Nothing to run. At start-up, `lifespan` in `app/main.py` creates the tables from `app/models.py` and adds the four topics. `db_setup.sql` is documentation only.

## 7. Run all the tests

```
python -m pip install -r requirements.txt
python -m pytest -v
```

105 tests (35 unit, 70 API). Each test uses its own in-memory database, so `piazza.db` is never touched.

## 8. Configuration variables

Copy `.env.example` to `.env` and edit it. Never commit `.env`.

| Variable | Required | Meaning |
|---|---|---|
| `SECRET_KEY` | yes | Signs the login tokens. The app will not start without it. Generate one with `openssl rand -base64 48`. |
| `DATABASE_URL` | no | SQLite file location. Default is `app/piazza.db`. |
| `ALGORITHM` | no | JWT algorithm, default `HS256`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | no | Token lifetime, default `60`. |
| `DEFAULT_POST_LIFETIME_MINUTES` | no | Default post lifetime, default `60`. |

## 9. SQLite database location

| Where | Location |
|---|---|
| Local run | `app/piazza.db` |
| Docker and the GCP VM | `/data/piazza.db` in the container, on a mounted volume (`/opt/piazza/data` on the VM) |

Set by `DATABASE_URL`. The image sets it to `sqlite:////data/piazza.db`.

## 10. Run the application locally

```
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs.

## 11. API reference

FastAPI generates the full documentation: Swagger UI at `/docs`, OpenAPI file at `/openapi.json`.

**Authentication.** Register with `POST /auth/register`, log in with `POST /auth/login`, then send `Authorization: Bearer <access_token>` on every other request. In `/docs`, click Authorize and paste the token without the word Bearer. Tokens last 60 minutes. Registration, login, `/health` and the docs need no token.

| Method | Endpoint | Purpose | Success |
|---|---|---|---|
| POST | `/auth/register` | Register a user | `201` |
| POST | `/auth/login` | Log in | `200`, access token |
| GET | `/auth/me` | The logged-in user | `200` |
| GET | `/topics` | The four topics | `200` |
| POST | `/posts` | Create a post | `201` |
| GET | `/posts` | Browse posts, optional `topic`, `status`, `limit`, `offset` | `200`, list |
| GET | `/posts/{post_id}` | One post | `200` |
| PUT | `/posts/{post_id}/reaction` | Set or replace your like or dislike | `200` |
| POST | `/posts/{post_id}/comments` | Add a comment | `201` |
| GET | `/topics/{topic}/most-active` | Most active live post in a topic | `200`, list of zero or one |
| GET | `/health` | Check the app is running | `200` |

Topics are `Politics`, `Health`, `Sport` and `Tech`. `status` is `Live` or `Expired`.

**Examples**

```json
POST /auth/register
{ "email": "don@example.com", "password": "example-test-password" }

201
{ "user_id": 1, "username": "don", "email": "don@example.com", "registered_at": "2027-01-15T09:30:00Z" }
```

```json
POST /auth/login
{ "email": "don@example.com", "password": "example-test-password" }

200
{ "access_token": "eyJhbGciOiJIUzI1NiIs...", "token_type": "bearer", "expires_in": 3600 }
```

```json
POST /posts          (expires_at must be in the future and carry a timezone)
{ "title": "Cloud computing discussion", "body": "What are the advantages of containers?",
  "topics": ["Tech"], "expires_at": "2027-06-01T12:00:00Z" }

PUT /posts/1/reaction        (value is "like" or "dislike")
{ "value": "like" }

POST /posts/1/comments
{ "body": "A comment" }
```

The most active post is the live post with the most likes plus dislikes (comments excluded). Ties go to the newest post. When the topic has no live post, the answer is `[]`.

**Errors.** Every error has the form `{"detail": "message"}`.

| Code | Meaning |
|---|---|
| `401` | Missing, invalid or expired token, or wrong login |
| `403` | An author tried to react to their own post |
| `404` | The post does not exist |
| `409` | Email or username already registered, or the post has expired |
| `422` | Invalid request data |

On reactions the checks run in this order: post exists (`404`), post is live (`409`), not the author (`403`).

## 12. Docker build and run instructions

Image on Docker Hub: `mcurtisdon/piazza:v1.0.0`
Digest:`sha256:sha256:3970c70d7facc261ecc61dcac498ffb63638ffef9de676d129f1803f1f5f38b7`

Build and run locally. The named volume keeps the database outside the container:

```
docker build -t mcurtisdon/piazza:v1.0.0 .
docker run -d --name piazza -p 8000:8000 --env-file .env -v piazza-data:/data mcurtisdon/piazza:v1.0.0
```

Check it at http://localhost:8000/health.

Deploy to the GCP VM: push to `main` (the pipeline deploys the image tagged with the commit SHA), or push a version tag:

```
git tag v1.0.0
git push origin v1.0.0
```

The pipeline runs the tests, pushes the image to Docker Hub, runs `deploy/deploy.sh` on the VM and checks `/health`. Verify through the VM's address: `curl http://<VM_IP>/health`.

## 13. Kubernetes deployment and cleanup instructions

The manifests live in `k8s/`: a Deployment (one replica, `Recreate` strategy), a LoadBalancer Service, a PersistentVolumeClaim mounted at `/data` (the SQLite location) and a ConfigMap. The JWT secret is a Kubernetes Secret created by a command. It is never committed.

Run these in Google Cloud Shell. Replace `<PROJECT_ID>` with Google Cloud project ID, `<REGION>` with region (for example `europe-west2`) and `<DOCKERHUB_USER>` with a Docker Hub username. The image name in `k8s/deployment.yaml` must also use Docker Hub username.

Create the cluster and deploy `v1.0.0`:

```
gcloud config set project <PROJECT_ID>
gcloud services enable container.googleapis.com
gcloud container clusters create-auto piazza-cluster --region <REGION>
gcloud container clusters get-credentials piazza-cluster --region <REGION>

kubectl create secret generic piazza-secret --from-literal=SECRET_KEY="$(openssl rand -base64 48 | tr -d '\n')"
kubectl apply -f k8s/
kubectl get service piazza -w
```

When `EXTERNAL-IP` appears, check `http://<EXTERNAL_IP>/health` and `http://<EXTERNAL_IP>/docs`.

Replace the Pod, then read a post again from the new Pod:

```
kubectl delete pod -l app=piazza
kubectl get pods -w
```

Update to the second image: set `version="1.0.1"` in `app/main.py`, push to `main`, push the tag `v1.0.1`, change the image line in `k8s/deployment.yaml` to `<DOCKERHUB_USER>/piazza:v1.0.1`, then:

```
kubectl apply -f k8s/deployment.yaml
kubectl rollout status deployment/piazza
```

Record the image digest of the running Pod:

```
kubectl get pod -l app=piazza -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'
```

Clean up :

```
kubectl delete -f k8s/
kubectl delete secret piazza-secret
gcloud container clusters delete piazza-cluster --region <REGION>
```

With one replica and SQLite, the API is briefly unavailable during an update, writes go through a single writer, and the app cannot scale out to more replicas.
