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
