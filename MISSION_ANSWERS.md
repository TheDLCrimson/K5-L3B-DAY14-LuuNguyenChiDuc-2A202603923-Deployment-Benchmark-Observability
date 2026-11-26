# Day 14 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

All line numbers refer to `01-localhost-vs-production/develop/app.py`.

1. **Hardcoded secrets (lines 17-18).**
   An API key and a database URL with its password are written in the code.
   Anyone who can read the repo gets them, git history keeps them after they are deleted, and rotating them needs a code change.
2. **Secret written to the log (line 34).**
   Every request prints the API key, so anyone with access to the logs also has the key.
3. **`print()` instead of logging (lines 33, 34, 38).**
   There are no levels or timestamps, a log tool cannot parse the lines, and the full question and answer are dumped.
4. **No config management (lines 21-22).**
   `DEBUG` and `MAX_TOKENS` are constants in the code, so each environment would need a code edit.
   Neither constant is even used, so changing them has no effect.
5. **No health check (lines 42-43 only comment on it).**
   The platform cannot tell that the agent is broken, so it cannot restart it.
6. **Binds to `localhost` (line 51).**
   Only the same machine can connect, so inside a container the port mapping cannot reach the app.
7. **Fixed port 8000 (line 52).**
   Railway and Render pass the port in the `PORT` variable, which the app ignores.
8. **`reload=True` (line 53).**
   The development file watcher adds a second process and restarts the server whenever a file changes.
9. **Question taken from the query string without limits (line 31).**
   The question ends up in access logs and proxy logs, and nothing limits its length.
10. **No shutdown handling in the app.**
    There is no hook to stop accepting traffic or to close resources before the process exits.

### Exercise 1.2: Running the basic version

Run with `python app.py` inside `01-localhost-vs-production/develop/` on 26/11/2026 (Windows, Python 3.12.1, FastAPI 0.162.5, uvicorn 0.54.0, which are newer than the lab's pins).

The `curl` command in `CODE_LAB.md` sends a JSON body, and this app rejects it, because `question: str` makes FastAPI read the question from the query string:

```text
$ curl -sS -i -X POST http://localhost:8000/ask -H 'Content-Type: application/json' -d '{"question": "Hello"}'
HTTP/1.1 422 Unprocessable Entity
date: Thu, 26 Nov 2026 07:16:27 GMT
server: uvicorn
content-length: 94
content-type: application/json

{"detail":[{"type":"missing","loc":["query","question"],"msg":"Field required","input":null}]}
```

With the question in the query string it answers:

```text
$ curl -sS -i -X POST 'http://localhost:8000/ask?question=Hello'
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:16:27 GMT
server: uvicorn
content-length: 126
content-type: application/json

{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

There is no health endpoint:

```text
$ curl -sS -i http://localhost:8000/health
HTTP/1.1 404 Not Found
date: Thu, 26 Nov 2026 07:16:27 GMT
server: uvicorn
content-length: 22
content-type: application/json

{"detail":"Not Found"}
```

The server console shows the key being printed (masked here):

```text
[DEBUG] Got question: Hello
[DEBUG] Using key: sk-<redacted>
[DEBUG] Response: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.
INFO:     127.0.0.1:1994 - "POST /ask?question=Hello HTTP/1.1" 200 OK
```

`netstat` showed the server listening on `127.0.0.1:8000` only.

**Observation:** it works on my machine, but it leaks its key, cannot be reached from outside, ignores the platform's port and gives the platform no way to check its health.

### Exercise 1.3: Comparison table

`app.py` and `config.py` below are the files in `01-localhost-vs-production/production/`.

| Feature | Develop | Production | Why important |
| --- | --- | --- | --- |
| Config | Constants in code (`app.py` 17-22) | One `Settings` class that reads environment variables (`config.py` 14-35) | The same build runs in every environment, with only the variables changed |
| Secrets | Hardcoded and printed (17-18, 34) | `os.getenv` with an empty default (`config.py` 27, 32) | Secrets stay out of git and logs, and can be rotated without a code change |
| Fail fast | None | Exits at startup if `AGENT_API_KEY` is missing in production (`config.py` 42-43) | A bad config stops the deploy instead of failing later for users |
| Host | `localhost` (51) | `0.0.0.0` (`config.py` 17, `app.py` 196) | Traffic from outside the container can reach the app |
| Port | Fixed 8000 (52) | `PORT` variable, default 8000 (`config.py` 18, `app.py` 197) | The cloud platform chooses the port |
| Debug and reload | Always reloading (53) | Only when `DEBUG=true` (`app.py` 198) | No file watcher or debug behaviour in production |
| Health check | None | `GET /health` (`app.py` 135-149) | Liveness: the platform restarts the app when it stops answering |
| Readiness | None | `GET /ready`, 503 while the ready flag is false (`app.py` 152-161) | Readiness: the load balancer sends traffic only to instances that can serve it |
| Logging | `print()`, including the secret (33-38) | `logging` with a JSON-like format, logging lengths and not content (`app.py` 28-31, 111-122) | Logs can be searched and filtered without exposing secrets or user text |
| Startup and shutdown | No hooks | `lifespan` hook and a `SIGTERM` log handler (`app.py` 39-67, 180-189) | A place to mark the app not ready and release resources; uvicorn itself drains the running requests |
| Request input | Query string (31) | JSON body, 422 when `question` is empty (`app.py` 102-108) | The question stays out of access logs and bad input gets a clear error |
| CORS | Not configured | Origins from `ALLOWED_ORIGINS` (`app.py` 77-82) | Controls which websites may call the API from a browser; the default `*` must be narrowed |
| Metrics | None | `GET /metrics` with uptime and version (`app.py` 164-173) | A first hook for monitoring, though it is not in Prometheus format |

Running the production version with `python app.py`:

```text
$ curl -sS -i -X POST http://localhost:8000/ask -H 'Content-Type: application/json' -d '{"question": "Hello"}'
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:16:35 GMT
server: uvicorn
content-length: 167
content-type: application/json
vary: Origin

{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","model":"gpt-4o-mini"}
```

```text
$ curl -sS -i http://localhost:8000/health
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:16:35 GMT
server: uvicorn
content-length: 129
content-type: application/json
vary: Origin

{"status":"ok","uptime_seconds":0.5,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:16:36.133931+00:00"}
```

With `ENVIRONMENT=production` and no `AGENT_API_KEY`, the process exited with code 1:

```text
ValueError: AGENT_API_KEY must be set in production!
```

### What the "production" version still gets wrong

These showed up when running it, and Part 6 has to avoid them.

1. **`.env` is never loaded.**
   With `PORT=8123` in `.env` the app still listened on 8000, while `PORT=8123` as an environment variable worked.
   `config.py` never calls `load_dotenv()`, although `python-dotenv` is in the requirements.
2. **A default run prints none of the app's logs.**
   The only app message was the "OPENAI_API_KEY not set" warning.
   `logging.warning` at `config.py` line 45 configures the root logger during the import, so the later `basicConfig` in `app.py` line 28 does nothing and `INFO` messages are dropped.
3. **The "JSON" logs are often not valid JSON.**
   With `OPENAI_API_KEY=dummy` the logs appeared, and `json.loads` accepted 4 of the 7 app lines and rejected 3.
   The rejected lines put a JSON string inside another string without escaping it:

   ```text
   {"time":"2026-11-26 14:17:19,970","level":"INFO","msg":"{"event": "startup", "app": "AI Agent", "version": "1.0.0", "env": "development", "port": 8000}"}
   ```

   The fix is a formatter that builds a dictionary and calls `json.dumps` once.
4. **Concurrent requests queue behind each other.**
   `/ask` is `async def` but calls the blocking `ask()`, which sleeps, so it holds the event loop.
   20 concurrent requests took 2.52 s and 2.67 s in two runs, against 0.17 s in both runs of the develop version, whose plain `def` runs in a thread pool.
5. **No authentication.**
   `/ask` returned 200 without any key, although the config has `AGENT_API_KEY`.
6. **A broken body causes a server error.**
   Sending `not-json` returned `500 Internal Server Error` instead of a 4xx.
7. **Readiness checks only a flag.**
   `/ready` does not test any dependency, so it would stay 200 if a database or Redis were down.

## Part 2: Docker

Measured on 26/11/2026 with Docker 29.9.3 on Docker Desktop for Windows.
Antivirus HTTPS scanning on this machine breaks `pip` inside containers, so the builds added `--build-context python:3.11=docker-image://local-ca/python:3.11` (and the same for `python:3.11-slim`).
That base is the official image plus the local root certificate, a layer of about 0.4 MB, and the lab's Dockerfiles are unchanged.

### Exercise 2.1: Dockerfile questions

File: `02-docker/develop/Dockerfile`.

1. **Base image:** `python:3.11` (line 8), the full Debian-based Python image with compilers and other build tools, 1.6 GB on disk.
2. **Working directory:** `/app` (line 11).
   Later `COPY`, `RUN` and `CMD` instructions work relative to it, and `pwd` inside the container printed `/app`.
3. **Why copy `requirements.txt` first (lines 14-20):** Docker caches each layer and reuses it while the instruction, the copied files and all earlier layers are unchanged.
   Dependencies change rarely and code changes often, so installing before copying the code keeps the install layer cached.
   Test on a copy of the files: add one line to `app.py` and rebuild, once with the lab's order and once with a variant that runs `COPY . .` before `pip install`.

   | Order | Rebuild time | `pip install` step |
   | --- | --- | --- |
   | `requirements.txt` first (lab's Dockerfile) | 4.8 s | `CACHED` |
   | All files first (test variant) | 42.5 s | ran again, 30.6 s |

4. **`CMD` or `ENTRYPOINT`:** `CMD` is the default command, and anything typed after the image name replaces it.
   `ENTRYPOINT` is the fixed executable, anything typed after the image name is appended to it as arguments, and only `--entrypoint` replaces it.
   When both exist, `CMD` supplies the default arguments of `ENTRYPOINT`.
   This image uses only `CMD ["python", "app.py"]` (line 30), so it can be replaced:

   ```text
   $ docker run --rm my-agent:develop python --version
   Python 3.11.18
   ```

   The exec (JSON array) form also makes Python process 1, so it receives the `SIGTERM` sent by `docker stop`.

### Exercise 2.2: Build and run

Built from the repo root, because the Dockerfile's `COPY` paths start there:

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -d --name p2-develop -p 8000:8000 my-agent:develop
```

As in Part 1, the JSON body from `CODE_LAB.md` is rejected and the query parameter works:

```text
$ curl -sS -i -X POST http://localhost:8000/ask -H 'Content-Type: application/json' -d '{"question": "What is Docker?"}'
HTTP/1.1 422 Unprocessable Entity
date: Thu, 26 Nov 2026 07:34:32 GMT
server: uvicorn
content-length: 94
content-type: application/json

{"detail":[{"type":"missing","loc":["query","question"],"msg":"Field required","input":null}]}

$ curl -sS -i -X POST 'http://localhost:8000/ask?question=What%20is%20Docker%3F'
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:34:32 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

Debugging the container with `docker exec` showed that it runs as `root` and ships `gcc` and `pip`:

```text
$ docker exec p2-develop sh -c "whoami; pwd; ls; which gcc pip; cat /proc/1/cmdline"
root
/app
__pycache__
app.py
requirements.txt
utils
/usr/bin/gcc
/usr/local/bin/pip
python app.py
```

`docker stop` finished in 1.5 s with exit code 0.

**Image size:** `docker images` reports 1.67 GB disk usage (426 MB content size).

### Exercise 2.3: Multi-stage build

File: `02-docker/production/Dockerfile`.

- **Stage 1, `builder` (lines 16-29):** starts from `python:3.11-slim`, installs `gcc` and `libpq-dev` with `apt-get`, then installs the Python packages into `/root/.local` with `pip install --user`.
- **Stage 2, `runtime` (lines 36-72):** starts again from a clean `python:3.11-slim`, creates the non-root `appuser`, copies only the installed packages and the code, and adds a `HEALTHCHECK` and a 2-worker `uvicorn` command.
- **Why it is smaller:** only the last stage becomes the image, so compilers, apt files and other build leftovers stay behind, and its base is the slim image.

```bash
docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .
```

| Image | Disk usage | Content size | Bytes (`docker image inspect`) |
| --- | --- | --- | --- |
| `python:3.11` base | 1.6 GB | not recorded | 1,598,918,012 |
| `python:3.11-slim` base | 187 MB | not recorded | 187,467,935 |
| `my-agent:develop` | 1.67 GB | 426 MB | 1,668,178,313 |
| `my-agent:builder` (`--target builder`) | 560 MB | 141 MB | 559,645,531 |
| `my-agent:advanced` | **240 MB** | **57.5 MB** | 240,209,423 |

- **Develop:** 1.67 GB
- **Production:** 240 MB
- **Difference:** 85.6% smaller by disk usage (86.5% by content size)

Where the saving comes from:

- The slim base accounts for 1,411 MB of the 1,428 MB saved.
- The second stage keeps another 319 MB out of the final image (builder 560 MB, runtime 240 MB).
  A single-stage slim build with the same steps would be about the builder's size, which is over the 500 MB limit of Part 6.
- The build log shows `pip` downloading ready-made wheels, with no compiling, so `gcc` is not needed for these two requirements and only slows the build (the `apt-get` step took 239 s).

Checks inside the final image:

```text
$ docker exec p2-advanced sh -c "whoami; which gcc pip uvicorn; cat /proc/1/cmdline"
appuser
/usr/local/bin/pip
/home/appuser/.local/bin/uvicorn
/usr/local/bin/python3.11 /home/appuser/.local/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

It runs as `appuser`, has no `gcc`, and `uvicorn` is process 1.
`pip` is still there because the slim base includes it, although the section README says the final image has none.
The health status was `healthy` after 35 s, and `docker stop` finished in 1.2 s with exit code 0.

### Exercise 2.4: Docker Compose stack

```text
                 Client (my machine)
                          |
                          |  HTTP :80   (:443 is published, but nothing listens on it)
                          v
 +------------------- network "internal" (bridge) ---------------------+
 |        nginx  (nginx:alpine)                                        |
 |        reverse proxy, 10 req/s per IP with burst 20 (not /health)   |
 |                          |                                          |
 |                          |  http://agent:8000                       |
 |                          v                                          |
 |        agent  (built from the Dockerfile, 2 uvicorn workers)        |
 |              |                                   |                  |
 |              |  redis://redis:6379/0             |  http://qdrant:6333
 |              v                                   v                  |
 |        redis (redis:7-alpine)            qdrant (qdrant:v1.9.0)     |
 |        volume redis_data                 volume qdrant_data         |
 +---------------------------------------------------------------------+
```

- **Services:** four containers start, `nginx`, `agent`, `redis` and `qdrant`.
- **Start order:** `redis` and `qdrant` must be healthy before `agent` starts (`depends_on` with `condition: service_healthy`), then `nginx` starts.
- **Communication:** all four share the `internal` network and reach each other by service name through Docker's DNS.
  Only `nginx` publishes ports, so the agent cannot be reached directly from the host.

The compose file needs an `.env.local`, and an empty one is enough:

```bash
cd 02-docker/production
touch .env.local
docker compose -p k5-day14-docker up -d --build
```

On this machine the command also took a second `-f` file that sets the certificate base described above.

```text
SERVICE   IMAGE                   STATUS                    PORTS
agent     k5-day14-docker-agent   Up 17 seconds (healthy)   8000/tcp
nginx     nginx:alpine            Up 17 seconds             0.0.0.0:80->80/tcp, [::]:80->80/tcp, 0.0.0.0:443->443/tcp, [::]:443->443/tcp
qdrant    qdrant/qdrant:v1.9.0    Up 29 seconds (healthy)   6333-6334/tcp
redis     redis:7-alpine          Up 28 seconds (healthy)   6379/tcp
```

Tests through Nginx:

```text
$ curl -sS -i http://localhost/health
HTTP/1.1 200 OK
Server: nginx
Date: Thu, 26 Nov 2026 07:38:49 GMT
Content-Type: application/json
Content-Length: 96
Connection: keep-alive
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"status":"ok","uptime_seconds":16.1,"version":"2.0.0","timestamp":"2026-11-26T07:38:49.112000"}

$ curl -sS -i -X POST http://localhost/ask -H 'Content-Type: application/json' -d '{"question": "Explain microservices"}'
HTTP/1.1 200 OK
Server: nginx
Date: Thu, 26 Nov 2026 07:38:49 GMT
Content-Type: application/json
Content-Length: 126
Connection: keep-alive
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

Network isolation and service names:

```text
$ curl -sS -i http://localhost:8000/health
curl: (7) Failed to connect to localhost port 8000 after 2230 ms: Could not connect to server

$ docker compose exec agent python -c "<connect to redis:6379 and qdrant:6333>"
redis:6379 -> 172.20.0.3 connected
qdrant:6333 -> 172.20.0.2 connected
```

Rate limiting: 60 `POST /ask` requests, 30 at a time, gave 38 responses with 200 and 22 with 429, while 60 requests to `/health` all returned 200.
One of the rejected responses, from a second burst:

```text
HTTP/1.1 429 Too Many Requests
Server: nginx
Date: Thu, 26 Nov 2026 07:39:17 GMT
Content-Type: text/plain
Content-Length: 45
Connection: keep-alive

{"error":"Too many requests","retry_after":1}
```

The stack was removed afterwards with `docker compose -p k5-day14-docker down -v`.

**Problems found in this stack:**

1. Redis and Qdrant run and are reachable, but `main.py` never uses `REDIS_URL` or `QDRANT_URL`, and `redis-cli dbsize` returned 0.
2. The file header says the agent has 2 replicas, but one `agent` container started; the "2" in practice is the number of uvicorn workers.
3. Port 443 is published, but `nginx.conf` only listens on 80, so an HTTPS request fails at the handshake.
4. The 429 response is sent as `text/plain` without the security headers, because the `add_header` lines have no `always` flag and Nginx then skips them on error responses.
5. The `version: "3.9"` line is obsolete, and Compose warns about it on every command.

## Part 3: Cloud Deployment

### Exercise 3.2: Render deployment

- **Platform:** Render (chosen instead of Railway, Exercise 3.1).
- **URL:** <https://day14-agent-v051.onrender.com>
- **What is deployed:** the Part 6 agent in `06-lab-complete/`, created from `06-lab-complete/render.yaml` as a Blueprint, which makes the web service and its Redis-compatible Key Value store together.
- **Screenshots:** [dashboard](screenshots/dashboard.png), [service running](screenshots/running.png), [test results](screenshots/test.png)

The four self-check commands (full commands in [DEPLOYMENT.md](DEPLOYMENT.md)), run on 26/11/2026:

| Request | Expected | Got |
| --- | --- | --- |
| `GET /health` | 200 | 200 |
| `GET /ready` | 200 | 200 |
| `POST /ask` without a key | 401 | 401 |
| `POST /ask` with the key | 200 | 200 |

The 12 calls with the key that followed returned 200 nine times and then 429 three times, so the limit of 10 per minute also works on Render's Redis.

### The other platform: `railway.toml` compared with `render.yaml`

Both files are in `06-lab-complete/`.

| Aspect | `railway.toml` | `render.yaml` | Why it differs |
| --- | --- | --- | --- |
| Scope | Build and deploy settings of one service | Every service of the project: the app and its store | Railway keeps the project layout in its dashboard and CLI; a Render Blueprint describes the infrastructure as code |
| Format | TOML with `[build]` and `[deploy]` | YAML list under `services` | Follows from the scope |
| Build | `builder = "DOCKERFILE"` and `dockerfilePath` | `runtime: docker`, `rootDir`, `dockerfilePath`, `dockerContext` | Render is told in the file which subfolder to build; on Railway the root directory is a service setting |
| Health check | `healthcheckPath` and `healthcheckTimeout` | `healthCheckPath` | Same idea, spelled differently |
| Redis | Added as a separate service in the dashboard or CLI | Declared as `type: keyvalue` | One Blueprint creates both and links them |
| Variables | Set in the dashboard or with the CLI | `envVars` with `value`, `generateValue` or `fromService` | `render.yaml` can state the wiring without containing a secret |
| Restart policy | `restartPolicyType` and retries | Not set in the file | Render manages restarts itself |
| Region and plan | Not in the file | `region` and `plan` | They are part of the declared infrastructure |

In both, the start command comes from the Dockerfile's `CMD`, which reads the `PORT` the platform provides.
The older examples in `03-cloud-deployment/` differ again: they build without Docker (`NIXPACKS`, `runtime: python`) and use `type: redis` and `autoDeploy`, which Render's documentation now replaces with `keyvalue` and `autoDeployTrigger`.

### Exercise 3.3: Cloud Run pipeline

`cloudbuild.yaml` runs four steps in a chain: run `pytest`, build the image tagged with the commit SHA and `latest`, push both tags to the registry, then deploy the SHA image to Cloud Run in `asia-southeast1` (1 to 10 instances, 512 MiB, public).
A failed step stops the chain, so code that fails its tests is never deployed.
`service.yaml` declares the service as code: 80 concurrent requests per instance, keys from Secret Manager, a startup probe on `/ready` and a liveness probe on `/health`.
Two gaps: nothing pulls `latest` before `--cache-from`, so a fresh build machine has no cache to use, and the deploy step passes only `OPENAI_API_KEY` although `service.yaml` also expects `AGENT_API_KEY`.

## Part 4: API Security

Run on 26/11/2026 with `python app.py` in each folder (Windows, Python 3.12.1, FastAPI 0.162.5, uvicorn 0.54.0).
Keys and tokens are masked.

### Exercise 4.1: API key authentication

File: `04-api-gateway/develop/app.py`, started with `AGENT_API_KEY` set to the demo value from the lab instructions.

- **Where is the key checked?**
  `verify_api_key` (lines 39-54) reads the `X-API-Key` header (line 36), and `/ask` depends on it (line 70).
  `/` and `/health` stay public.
- **What happens with a wrong key?**
  A missing key gives 401 and a wrong key gives 403, and the agent is not called.
  The Part 6 contract asks for 401 in both cases.
- **How to rotate the key?**
  Change `AGENT_API_KEY` and restart, because it is read once at import (line 35).
  After a restart with a new value, the old key got 403 and the new one 200.
  With a single key all clients must switch at the same moment, so rotation without downtime would need the app to accept the old and new keys for a while.

```text
$ curl -sS -i -X POST -H 'Content-Type: application/json' -d '{"question": "Hello"}' http://localhost:8000/ask
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 07:44:36 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

$ curl -sS -i -X POST -H 'X-API-Key: wrong-key' -H 'Content-Type: application/json' -d '{"question": "Hello"}' http://localhost:8000/ask
HTTP/1.1 403 Forbidden
date: Thu, 26 Nov 2026 07:44:36 GMT
server: uvicorn
content-length: 29
content-type: application/json

{"detail":"Invalid API key."}

$ curl -sS -i -X POST -H "X-API-Key: $AGENT_API_KEY" -H 'Content-Type: application/json' -d '{"question": "Hello"}' http://localhost:8000/ask
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:44:36 GMT
server: uvicorn
content-length: 114
content-type: application/json

{"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

Weaknesses found:

1. With `AGENT_API_KEY` unset, the default key written in line 35 was accepted (200), so anyone who reads the code could call the API.
2. The key is printed to the console at startup (lines 91-92).
3. Keys are compared with `!=` (line 49) instead of the constant-time `secrets.compare_digest`.
4. A correct key with the body `not-json` returned 500.

### Exercise 4.2: JWT authentication

Files: `04-api-gateway/production/auth.py` and `app.py`.

The flow:

1. The client sends a username and password to `POST /auth/token` (`app.py` 105-118), which checks them (`auth.py` 70-75).
2. The server signs an HS256 token holding `sub`, `role`, `iat` and an `exp` 60 minutes ahead (`auth.py` 35-43).
3. The client sends `Authorization: Bearer <token>` with each request.
4. `verify_token` checks the signature and expiry and reads the user and role from the token, with no database lookup (`auth.py` 46-67).

The `POST /token` login with `admin` in `CODE_LAB.md` returns 404; the working one is `POST /auth/token` with the `student` account from the section README.

```text
$ curl -sS -i -X POST -H 'Content-Type: application/json' -d '{"question": "Explain JWT"}' http://localhost:8000/ask
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 07:44:45 GMT
server: uvicorn
www-authenticate: Bearer
content-length: 76
content-type: application/json
vary: Origin
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}

$ curl -sS -i -X POST -H 'Authorization: Bearer <token>' -H 'Content-Type: application/json' -d '{"question": "Explain JWT"}' http://localhost:8000/ask
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:44:45 GMT
server: uvicorn
content-length: 192
content-type: application/json
vary: Origin
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"question":"Explain JWT","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}
```

Token tests against the local server:

| Test | Result |
| --- | --- |
| Decode the payload without any key | Readable: `sub`, `role`, `iat`, `exp`; a JWT is signed, not encrypted |
| Change `role` to `admin` and keep the old signature | 403 `Invalid token.` |
| Expired token | 401 `Token expired. Please login again.` |
| Student token on `/admin/stats` | 403 `Admin only` |
| New `admin` token signed with the default secret, without logging in | **200 on `/admin/stats`** |

Weaknesses found:

1. `JWT_SECRET` has a default value in the code (`auth.py` line 22), so if the variable is unset anyone with the repo can create admin tokens, as the last row shows.
   The app should refuse to start without it.
2. Demo passwords are stored in plain text (`auth.py` 27-30) and printed at startup (`app.py` 199-201).
3. `ENVIRONMENT=production` hides `/docs` (404), but `/redoc` and `/openapi.json` still returned 200.

### Exercise 4.3: Rate limiting

File: `04-api-gateway/production/rate_limiter.py`.

- **Algorithm:** a sliding window that stores one timestamp per request, drops those older than 60 s and rejects when the limit is already reached (lines 29-71).
  The docstring calls it a "sliding window counter", but keeping every timestamp is the sliding window **log** variant.
- **Limit:** 10 requests per minute for `user` and 100 for `admin` (lines 86-87).
- **Admin bypass:** there is no bypass; the `role` claim in the token selects the admin limiter (`app.py` line 141).
  20 requests in a row as `teacher` all returned 200.

20 requests in a row as `student` on a fresh server:

| Request | Status | Detail |
| --- | --- | --- |
| 1-10 | 200 | `requests_remaining` counted down from 9 to 0 |
| 11-20 | 429 | `Rate limit exceeded`, retry after 59 s |

```text
$ curl -sS -i -X POST -H 'Authorization: Bearer <token>' -H 'Content-Type: application/json' -d '{"question": "Test 21"}' http://localhost:8000/ask
HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 07:44:50 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795679150
retry-after: 59
content-length: 98
content-type: application/json
vary: Origin
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Weaknesses found:

1. The counters live in process memory: after a server restart the same token got 200 again with 9 requests remaining, and each extra instance would count separately.
2. `/auth/token` has no limit: 30 wrong passwords in a row gave 30 responses with 401 and none with 429.
3. The middleware tries to remove the `server` header (`app.py` 83-85), but responses still carry `server: uvicorn`.

### Exercise 4.4: Cost guard

**How the lab's version works** (`production/cost_guard.py`): before calling the model, `check_budget` blocks a user who has spent $1 that day (402) or everyone once the global total reaches $10 (503), and warns at 80%.
After the call, `record_usage` adds the token cost.
Calling the class directly with a $0.001 budget and $0.00045 per request, request 4 was refused with 402.

Its problems:

1. The check ignores the cost of the coming request: one large request passed and spent $0.75 against a $0.001 budget.
2. The global total is never reset, because `_global_today` (line 50) is set and never read.
   Even after setting that date to an old day, the old total still returned 503 to a new user.
3. `app.py` line 160 returns the amount **spent** as `budget_remaining_usd`: it grew from 0.000016 to 0.000193 over 10 requests, while `/me/usage` showed 0.999807 remaining.
4. Spending is held in memory, so a restart clears it.
5. The error says the budget resets at midnight UTC, but the day comes from local time (`time.strftime`).

**My implementation:** $10 per user per month, stored in Redis.

```python
import math
from datetime import datetime, timezone

import redis

r = redis.Redis(decode_responses=True)

MONTHLY_BUDGET_USD = 10.0
MICRO = 1_000_000          # money is stored as whole micro-dollars, so sums stay exact
KEY_TTL = 35 * 24 * 3600   # old months clean themselves up

# Redis runs a Lua script as one step, so no other request can slip in between the check and the add.
CHECK_AND_SPEND = r.register_script("""
local spent = tonumber(redis.call('GET', KEYS[1]) or '0')
if spent + tonumber(ARGV[1]) > tonumber(ARGV[2]) then
  return 0
end
redis.call('INCRBY', KEYS[1], ARGV[1])
redis.call('EXPIRE', KEYS[1], ARGV[3])
return 1
""")


def check_budget(user_id: str, estimated_cost: float) -> bool:
    """True and reserve the money if the user stays within this month's budget, else False."""
    if estimated_cost < 0:
        raise ValueError("estimated_cost cannot be negative")
    month = datetime.now(timezone.utc).strftime("%Y-%m")  # a new month means a new key
    cost = math.ceil(round(estimated_cost * MICRO, 3))    # round up: never undercount
    limit = int(MONTHLY_BUDGET_USD * MICRO)
    return bool(CHECK_AND_SPEND(keys=[f"budget:{user_id}:{month}"], args=[cost, limit, KEY_TTL]))
```

Approach:

- **Monthly reset:** the month is part of the key, so a new month starts at zero without any reset job.
- **Reservation:** the estimated cost is added in the same step as the check, before the model is called, so a request that would cross the limit is refused.
  A real service would then correct the figure with the actual token count.
- **Atomic:** the Lua script stops two requests from both passing on the same old total.
- **Shared and durable:** every instance reads the same Redis key, and a restart of the app does not clear it.
- **Fail closed:** if Redis is unreachable the call raises an error, so nothing is spent unchecked.

Test against a real Redis (`redis:7-alpine`): 200 simultaneous calls of $0.10 against the $10 budget, where exactly 100 should pass.
The lab's suggested solution reads, compares and then adds in separate steps.

| Run | Lab solution: allowed / recorded spend | Atomic script: allowed / recorded spend |
| --- | --- | --- |
| 1 | 151 / $15.10 | 100 / $10.00 |
| 2 | 198 / $19.80 | 100 / $10.00 |
| 3 | 194 / $19.40 | 100 / $10.00 |

Other checks: spending exactly $10.00 was allowed and the next $0.000001 refused, a second user was unaffected, a user whose previous month was used up could spend again, and a negative cost was rejected.

**Why both limits:** the rate limit protects capacity by capping how fast requests arrive, while the cost guard protects money, since a few very long requests can be expensive without ever reaching the rate limit.

## Part 5: Scaling & Reliability

Measured on 26/11/2026 in Linux containers on Docker Desktop, because Windows cannot send `SIGTERM`.

### Exercise 5.1: Health checks

File: `05-scaling-reliability/develop/app.py`, which already implements both endpoints.

| | `GET /health` (lines 104-144) | `GET /ready` (lines 147-168) |
| --- | --- | --- |
| Question it answers | Is the process alive? | Can this instance take traffic now? |
| What it checks | Uptime and memory (`degraded` from 90%, still 200) | The `_is_ready` flag, 503 when false |
| Platform reaction to failure | Restart the instance | Stop sending it traffic, without restarting |

```text
$ curl -sS -i http://localhost:8000/health
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:51:42 GMT
server: uvicorn
content-length: 185
content-type: application/json

{"status":"ok","uptime_seconds":0.4,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:51:42.930725+00:00","checks":{"memory":{"status":"ok","used_percent":10.0}}}

$ curl -sS -i http://localhost:8000/ready
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:51:42 GMT
server: uvicorn
content-length: 37
content-type: application/json

{"ready":true,"in_flight_requests":1}
```

**A busy instance looks dead.**
While one 3-second `/ask` was running, `/health` took 2.75 s to answer, against milliseconds when idle.
`/ask` is `async def` but calls a blocking sleep (lines 93-97), which stalls the event loop, so a probe with a short timeout would restart a healthy instance.
In a test copy that only changes `async def ask_agent` to `def ask_agent`, `/health` answered in 0.01 s during a request.

### Exercise 5.2: Graceful shutdown

How the code works: `handle_sigterm` (lines 175-187) only logs, and uvicorn does the real work.
On `SIGTERM` it stops listening, waits for the running requests (up to `timeout_graceful_shutdown=30`, line 198), then runs the shutdown half of `lifespan` (lines 54-66).

Test: the app runs as process 1 in a container, each request takes 3 s, and the signal is sent 0.5 s after the requests.

| Scenario | Lab code (`async def`) | Test copy (`def`) | Exit code |
| --- | --- | --- | --- |
| `SIGTERM`, 1 request | 1 of 1 finished | 1 of 1 finished | 0 |
| `SIGTERM`, 2 requests together | **1 of 2** finished | 2 of 2 finished | 0 |
| `docker stop`, 5 requests together | **1 of 5** finished | 5 of 5 finished | 0 |
| `SIGKILL`, 1 request | 0 of 1 finished | 0 of 1 finished | 137 |

Server log from the lab code with 2 requests:

```text
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     172.17.0.1:57090 - "GET /health HTTP/1.1" 200 OK
INFO:     Shutting down
INFO:     172.17.0.1:57100 - "POST /ask?question=hello HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
2026-11-26 07:53:08,200 INFO 🔄 Graceful shutdown initiated...
2026-11-26 07:53:08,200 INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
INFO:     Finished server process [1]
```

The custom handler's `Received signal 15` message came after these lines, once uvicorn had finished.

What this shows:

1. **A request in flight does complete** after `SIGTERM`, while `SIGKILL` cannot be caught and cuts it off.
2. **The lab code still loses queued requests.**
   Only one `POST` appears in the log: the others were waiting behind the blocked event loop and their connections were closed, yet the exit code was 0 and the log said "Shutdown complete".
   The one-word change to `def` fixed it.
3. **`/ready` never returned 503 during shutdown**, although the section README says it does.
   Probes sent during the drain got no HTTP response, because uvicorn stops listening before `lifespan` sets `_is_ready = False` (line 55).
   For the same reason the waiting loop (lines 59-64) never printed its message.
4. **The grace periods must match.**
   Uvicorn allows 30 s, but `docker stop` kills after 10 s by default, so a longer request would still be cut off.

### Exercise 5.3: Stateless design

File: `05-scaling-reliability/production/app.py`.

- **The anti-pattern:** history kept in a dictionary in the process, so each instance only knows the requests it served itself, and a restart loses everything.
- **The lab's design:** each session is one Redis key, written with `SETEX` and a 1-hour TTL (`save_session` 59-65), read by any instance (`load_session` 68-73) and capped at 20 messages (`append_to_history` 76-90).
- **Result:** after 12 conversations there were 12 `session:*` keys in Redis, and one checked key had 3598 s left to live.

The same 3-instance stack, tested with `test_stateless.py` (5 turns, so 10 messages expected):

| `REDIS_URL` | Messages in history | `/ready` |
| --- | --- | --- |
| The real Redis | 10 of 10 | 200 |
| A host that does not exist (each instance falls back to memory) | **2 of 10**, in both runs | 200 |

The second row shows what stateful instances do, and also two flaws:
if Redis cannot be reached at startup, the app silently falls back to a dictionary (lines 34-45) while `/ready` still says it is ready,
and the test script printed "Session history preserved" even with 2 of 10, because line 82 prints it unconditionally.

### Exercise 5.4: Load balancing

```bash
cd 05-scaling-reliability/production
touch .env.local
docker compose -p k5-day14-scaling up -d --build --scale agent=3
```

```text
NAME                       STATUS                    PORTS
k5-day14-scaling-agent-1   Up 16 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-2   Up 14 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-3   Up 13 seconds (healthy)   8000/tcp
k5-day14-scaling-nginx-1   Up 13 seconds             0.0.0.0:8080->80/tcp, [::]:8080->80/tcp
k5-day14-scaling-redis-1   Up 27 seconds (healthy)   6379/tcp
```

```text
Client -> Nginx :8080 -> round robin -> agent-1 / agent-2 / agent-3 -> Redis
```

10 requests to `POST /chat` (the stack serves port 8080 and `/chat`, not port 80 and `/ask`) rotated through the three instances in a fixed order, 4, 3 and 3 requests.
The access logs agree: 6, 4 and 5 `POST /chat` lines per container, 15 in total including the 5 from the test script.
Nginx names the chosen instance in a response header:

```text
$ curl -sS -i -X POST -H 'Content-Type: application/json' -d '{"question": "What is Docker?"}' http://localhost:8080/chat
HTTP/1.1 200 OK
Server: nginx/1.31.10
Date: Thu, 26 Nov 2026 08:05:21 GMT
Content-Type: application/json
Content-Length: 241
Connection: keep-alive
X-Served-By: 172.22.0.5:8000

{"session_id":"6af4f847-1294-48b3-acd3-ffeb2986bd35","question":"What is Docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!","turn":2,"served_by":"instance-f91ec8","storage":"redis"}
```

### Exercise 5.5: Test stateless

`python test_stateless.py` (questions and answers left out):

```text
Request 1: [instance-4c9c5d]
Request 2: [instance-f91ec8]
Request 3: [instance-6ec29b]
Request 4: [instance-4c9c5d]
Request 5: [instance-f91ec8]
Total requests: 5
Instances used: {'instance-6ec29b', 'instance-f91ec8', 'instance-4c9c5d'}
Total messages: 10
```

Three instances served one conversation and the history was complete.

The script does not stop any instance, so that was done by hand: 3 turns, then `docker kill` on the instance that served the last one, then 6 more turns in the same session.

| Turn after the kill | Status | Time | `X-Served-By` |
| --- | --- | --- | --- |
| 1 | 200 | 0.14 s | `172.22.0.4` |
| 2 | 200 | 0.16 s | `172.22.0.3` |
| 3 | 200 | **60.21 s** | `172.22.0.5` (dead), then `172.22.0.4` |
| 4 | 200 | 0.13 s | `172.22.0.4` |
| 5 | 200 | 0.14 s | `172.22.0.3` |
| 6 | 200 | 0.15 s | `172.22.0.4` |

No request failed and the history held all 18 messages of the 9 turns, because the state was never inside the dead instance.

**Problems found in this stack:**

1. **A dead instance stalls a request for 60 s.**
   Nginx waits its default `proxy_connect_timeout` of 60 s before trying another instance.
   In a test copy of `nginx.conf` with `proxy_connect_timeout 2s;`, the same case took 2.13 s.
2. **Simultaneous turns lose messages.**
   8 requests at once on one session should store 16 messages, but five trials stored 15, 15, 10, 14 and 14, while all requests returned 200.
   `append_to_history` reads the whole session, changes it and writes it back, so instances overwrite each other.
   Appending to a Redis list with `RPUSH` and `LTRIM` would avoid the read-modify-write.
3. **New instances get no traffic.**
   After scaling to 5, 30 requests still reached only 3 instances, and all 5 only after restarting Nginx.
   The `upstream` block resolves `agent` when Nginx starts, and the `resolver` line (`nginx.conf` line 5) does not change that.
4. **Redis is a single point of failure.**
   With Redis stopped, `/health` returned 200 with `degraded`, `/chat` returned 500 after 4 s, and `/ready` returned 503 only after 12 s.
   The Redis client sets no short timeout, and Nginx retries a 503 on up to three instances (`proxy_next_upstream`).
   `/ready` was 200 again once Redis was back.
5. **The turn counter is off by one.**
   The first message of a new session reports `"turn": 2`, because line 154 counts the current question and then adds 1.

The stack was removed afterwards with `docker compose -p k5-day14-scaling down -v`.

## Part 6: Final Project

### Checklist output

`python check_production_ready.py` (unmodified), full mode, on 26/11/2026.
It ran in a Linux container with Python 3.11, the lab's `requirements.txt` and access to Docker, because Windows cannot send `SIGTERM`.
It ended with all 12 criteria passed and exit code 0.

```text
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
```

Measured by the same run: image 238 MB, `docker stop` finished in under 1 s with exit code 0.

### Design decisions

| Decision | Reason |
| --- | --- |
| `/ask` is a plain `def` | The blocking model call runs in a thread pool, so queued requests are not lost on shutdown (Part 5) |
| `/health` is `async def` and checks nothing | It answers even when all worker threads are busy, and a Redis outage does not cause restarts |
| Rate limit and budget are Lua scripts in Redis | Check and update happen in one step across workers and instances (Part 4) |
| The estimated cost is reserved, then corrected | Simultaneous requests cannot overspend; near the limit a burst may be refused early |
| Redis errors give 503 | Without Redis the limits cannot be checked, so requests are refused instead of let through |
| No in-memory fallback | A silent fallback loses shared state while still looking ready (Part 5) |
| `noeviction` on Redis | Budget counters are never dropped to free memory |
| Config checked before `uvicorn` starts | With 2 workers, a bad config made uvicorn restart failing workers instead of exiting |
| 25 s drain, 30 s platform grace | The app finishes running requests before it can be killed |

### Further tests

These go beyond the checker, run against the built image with a Redis limited to 50 clients.

| Test | Result |
| --- | --- |
| 60 simultaneous requests, limit 10, three runs | Exactly 10 accepted each time, 50 got 429 with `Retry-After` |
| 100 simultaneous requests, budget $0.003, three runs | Recorded spend stayed under the budget, the rest got 402 |
| Sequential requests until refused | Stopped at 2700 of 3000 micro-dollars, one reservation short of the limit |
| Missing, wrong, empty or non-ASCII key | 401 |
| Broken JSON, blank, oversized or non-text question | 422 |
| Model raises an exception | 500 with a plain message, reservation returned, traceback only in the log |
| Redis stopped, then started | `/health` 200, `/ready` and `/ask` 503, recovery without an app restart |
| 2000 requests, 100 at a time | All 200, 27 Redis connections, 132 MiB of memory |
| `docker stop` with 30 requests of 3 s each running | All 30 finished, exit code 0 |
| Logs | One JSON object per line, without the API key, question or query string |
| `ENVIRONMENT=production` | API docs return 404; without `AGENT_API_KEY` the container exits with code 1 |

## AI log

Tool used: Claude Code (Anthropic), on 26/11/2026.

| Kind of use | What I asked for | What I received | My part, and how it was checked |
| --- | --- | --- | --- |
| Drafting answers | Work through the exercises of Parts 1-5 | Draft answers built on commands run on my laptop, with their real output and the flaws found | I went through the lab part by part and committed after each stage; the outputs and measurements come from those runs |
| Writing code | Build the Part 6 agent to the checklist, and the Part 7 changes (question-length metric, knowledge base entries, CI job, Dockerfile fix) | Code and configuration in `06-lab-complete/` and `.github/` | Checked with the unmodified `check_production_ready.py` (12/12) and with concurrency, failure and shutdown tests |
| Research | Render's current Blueprint rules | A summary of the official documentation | Confirmed by a successful Blueprint deployment |
| Deployment | Deploy to Render and test it | `render.yaml`, `DEPLOYMENT.md` and a test script that never prints the key | I chose Render, created the Blueprint services and ran the test with my own key; the first run returned 401 because the wrong value reached the server, and the rerun passed |
| Experiments and report | Run the load tests, evals, scaling and failure experiments, and write `BENCHMARK_REPORT.md` | Scripts that ran them on my laptop, the JSON and CSV reports and the written analysis | I captured the Render, Grafana, Jaeger and Prometheus screenshots and retook the two traces so the duration and exception show; the report's numbers were checked against the files by script |
| Review | Look for secrets, personal data and mismatches | Fixes such as removing a local file path from the eval reports | No secret is committed; the API key exists only on Render |
