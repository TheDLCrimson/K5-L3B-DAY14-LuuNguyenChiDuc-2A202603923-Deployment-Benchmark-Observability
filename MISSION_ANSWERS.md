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
