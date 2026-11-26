# Benchmark & Observability Report - Day 14

**Họ tên:** Lưu Nguyễn Chí Đức (2A202603923)

**Ngày chạy:** 26/11/2026

**Môi trường:** Windows 11 laptop, Intel i7-10750H (6 cores, 12 threads), 15.8 GB RAM.
Part 7 `develop/`: Python 3.12.1 on Windows (FastAPI 0.162.5, uvicorn 0.54.0, httpx 0.28.1).
Part 7 `production/`: Docker 29.9.3 on Docker Desktop (12 CPU, 7.6 GiB).

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
| --- | --- | --- |
| p95 latency `/ask` | < 500 ms | The normal path takes about 190-300 ms and the injected slow path about 1.7 s, so the SLO breaks once more than 5% of requests are slow |
| Error rate `/ask` | < 2 % | The mock model fails 1% of calls by default; 2% leaves room for chance but catches a real rise |
| Accuracy trên golden dataset | ≥ 95 % | With 23 questions this allows one wrong answer; the first v2 (91.3%) did not meet it |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### Exercise 7.1: metrics

- **Counter:** `http_requests_total`. **Gauge:** `agent_in_flight_requests`. **Histogram:** `http_request_duration_seconds`.
- **Added:** the histogram `agent_question_length_chars` in `develop/app.py`; after one 40-character question it showed `_count 1.0` and `_sum 40.0`.
- **Why the `route` label uses the route template:** with the real URL, every unknown address a scanner tries would create a new time series and Prometheus would run out of memory.
  Calls to `/wp-admin`, `/.env`, `/a1b2c3` and `/zzz` all landed in one series, `route="unmatched"` with value 4.

All load tests below call `http://127.0.0.1:8002`.
On this Windows machine `localhost` first tries IPv6, where the agent does not listen, so a new connection cost 263.1 ms with `load_test.py`'s client and 2274.8 ms with `run_eval.py`'s, against 3.3 ms and 225.1 ms for `127.0.0.1`.
A first run with `localhost` is kept in `reports/windows-localhost/`: with no slow requests it showed p95 459.3 ms, against 221.1 ms here.
The connection timings are in `reports/evidence/localhost_connect_times.txt`.

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 4.04 | 199.4 | 296.2 | 1686.8 | 1.67% | PASS |
| 10 | 32.81 | 186.5 | 1661.1 | 1696.4 | 1.00% | FAIL (p95) |
| 50 | 106.24 | 201.2 | 271.6 | 1700.1 | 1.00% | PASS |
| 100 | 48.05 | 467.6 | 4108.3 | 4389.3 | 0.33% | FAIL (p95) |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

No.
10 times the concurrency gave 8.1 times the throughput, 50 times gave 26 times, and at 100 it fell to less than half of the value at 50.
Most of a request is waiting for the mock model, and the async agent waits on many requests at once, so throughput first grows with concurrency until something else becomes the limit.

At 100 that limit is not the agent's own work.
A separate run compared the client's latency with the agent's request log (`reports/client-vs-server/`):

| Concurrency | Client p95 (ms) | Agent log p95 (ms) |
| --- | --- | --- |
| 10 | 222.1 | 220.1 |
| 50 | 445.6 | 215.0 |
| 100 | 3970.3 | 335.8 |

The extra time is spent outside the agent's request handling, in the load generator or the connection layer, so the 100 row does not show the agent's capacity.

The same table shows how noisy short runs are: p95 at concurrency 10 was 1661.1 ms in one run and 222.1 ms in the other.
The run takes 300 requests and about 3% are slow, so it sits close to the 5% share that decides p95.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
| --- | --- | --- | --- |
| 0 | 182.8 | 221.1 | 224.9 |
| 0.03 (mặc định) | 250.1 | 240.9 | 1708.0 |
| 0.1 | 365.1 | 1694.1 | 1714.8 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

p99 reacts first: with 3% slow requests it went from 224.9 to 1708.0 ms, while the average rose only 67.3 ms and p95 19.8 ms.
At 10% slow requests, more than 5% of all requests, p95 jumped to 1694.1 ms as well.
The average was still only 365.1 ms, so an SLO such as "average under 500 ms" would pass while one user in ten waited about 1.7 s.
A percentile states how many users are affected, which an average hides.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
| --- | --- | --- | --- |
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100% (23/23) |
| Avg tokens / câu | 56.8 | 109.0 | 114.5 |
| Tổng cost (USD) | 0.0004 | 0.000759 | 0.000798 |
| Cost / câu đúng (USD) | 0.00040035 | 0.00003616 | 0.00003469 |
| Quality gate | FAIL (min 80%) | PASS (min 80%) | PASS (min 100%, no regression) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
| --- | --- | --- |
| `security-02` | `token`, `hết hạn`, `chữ ký` | Added a knowledge base entry about API keys and JWT, retrieved by `jwt` |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Added an entry about the Kubernetes HPA, retrieved by `hpa`, `kubernetes` or `autoscal` |

Both had no matching document, so the agent gave a generic answer.
The golden dataset was not changed.
The same two entries were copied to `production/utils/mock_llm.py`.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

v2 uses 1.9 times the tokens per question (109.0 against 56.8) and 1.9 times the total cost, because the retrieved document lengthens both the prompt and the answer.
Its eval p50 latency is about 21 ms higher (194.2 against 173.1 ms).
In return accuracy rises from 4.3% to 91.3%, so each **correct** answer is about 11 times cheaper (0.00003616 against 0.00040035 USD).
Cost per question would favour v1, although v1 almost never answers correctly; cost per correct answer measures what the money buys.

**Quality gate in CI:** `.github/workflows/eval.yml` starts agent v2 on every pull request and runs `run_eval.py --min-accuracy 0.85 --baseline reports/eval_v2_fixed.json`.
The script exits with code 1 when accuracy is too low or a question that passed in the baseline now fails, which fails the job.
To block the merge, the `eval` check must also be marked as required in the branch protection rules.
The job's steps were run in a clean Linux container (`reports/evidence/ci_gate_check.txt`): v2 exited with 0, and v1 exited with 1 with 22 regressions.
Run by hand against the first v2 report, v1 also exited with 1 (20 regressions, in `reports/evidence/develop_benchmark_run.log`).
On GitHub Actions the job passed on commit `e3a5210` with 23 of 23 and no regressions ([run 45808521851](../../actions/runs/45808521851)).

---

## 4. Observability stack (production)

Stack started with `docker compose -p k5-day14-observability`: 2 agent instances, Nginx, Prometheus, Grafana, Jaeger and Locust.
`promtool test rules` on the lab's alert tests reported `SUCCESS`.

**One fix was needed to run it.**
As shipped, the agent container crashed with `ModuleNotFoundError: No module named 'uvicorn'`: `production/Dockerfile` gives the user the home `/app` but copies the packages to `/home/agent/.local`.
Adding `ENV PYTHONUSERBASE=/home/agent/.local` fixed it.

### Exercise 7.4: readings with 30 users and default settings

1. **p95 and average:** p50 173.6 ms, average 232.4 ms, p95 293.2 ms, p99 1833.5 ms.
   p95 is only about 61 ms above the average, but p99 is about 8 times the average: a small group of requests (3% are made slow) waits far longer.
   The average hides them, and p95 does not see them while they are under 5%.
   The error rate at the same moment was 0.8%, close to the mock model's 1%.
2. **Balance:** yes, each of the 2 instances served 9.38 requests per second.
3. **Input and output tokens:** 1455.8 against 768.3 tokens per second, because each prompt carries the system prompt, the retrieved document and the question, while the answer is only the document text.
4. **`curl http://localhost:8080/metrics`:** `404 Not Found`, because Nginx blocks that path.
   Metrics reveal routes, traffic and cost, so only Prometheus reads them, directly from the agents on the internal network.

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải: [grafana-dashboard.png](screenshots/grafana-dashboard.png)
- [x] Một trace chậm trong Jaeger: [jaeger-slow-trace.png](screenshots/jaeger-slow-trace.png)
- [x] Một trace lỗi trong Jaeger (có event `exception`): [jaeger-error-trace.png](screenshots/jaeger-error-trace.png)
- [x] Trang Alerts của Prometheus với 2 alert đang firing: [prometheus-alert-firing.png](screenshots/prometheus-alert-firing.png)

The screenshots come from a final run with `MOCK_ERROR_RATE=0.2` and `MOCK_SLOW_RATE=0.3` together: the dashboard shows an error rate of 20.16% and p95 of 1.89 s.
The raw Prometheus readings, alert timings and both traces behind sections 4 and 5 are in `reports/evidence/observability_experiments.json`.

### 4.2 Thí nghiệm "phá hệ thống"

30 Locust users ran throughout.
Time is measured from issuing the change until Prometheus reported `firing`, polled every 2 s.

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
| --- | --- | --- | --- | --- |
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 84.5 s (pending at 24.1 s) | Error rate: 0.5% to 19.8% |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 140.6 s (pending at 20.3 s) | Latency p95: 290 to 1921 ms (average 219 to 661 ms) |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | 143.5 s (pending at 23.0 s) | Cost burn rate: $15.76/h on the 5-minute panel when it fired; the 1-minute rate was $34.42/h against $2.45/h with the small model |
| D | `docker pause` 1 instance | `AgentInstanceDown` | 40.2 s (pending at 10.1 s) | Instances up: 2 to 1 |
| E | `AGENT_VERSION=v1` | None in 210 s | not applicable | Tokens/s fell by more than half (input 1500 to 688); retrieval hit ratio lost its data |

What the experiments showed:

- **Pending is not firing.**
  Each time the agents were recreated, `AgentInstanceDown` went `pending` for a moment, and its `for: 30s` stopped a false alarm.
- **The cost alert fires on normal traffic.**
  At 30 users the default setup spent about $1.8 to $2.5 per hour, around the $2 threshold, and `LLMCostBurnRateHigh` was already firing during A and B.
  It was quiet when C started only because the agents had just run the cheaper v1, so the threshold should be set above the normal spend.
- **D: the 504 errors are invisible to the agent.**
  Nginx logged 30 responses with 504 while the instance was paused, but the agents' own counters show only the injected 503s, and the dashboard error rate stayed near 1%.
  The failures happen in Nginx, which waits `proxy_read_timeout` (10 s) on the frozen instance, so the load balancer needs its own monitoring.
- **E: infrastructure looked better while quality collapsed.**
  p95 improved from 294 to 197 ms, yet this version answers 4.3% of the golden dataset correctly.

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

Only by measuring answers.
Run the eval with its quality gate before every deploy, and again on a schedule against the running service, publishing accuracy as a metric with its own alert.
In production, add a check on a sample of real answers (an LLM judge or user feedback), and alert when expected signals disappear, such as no retrieval results or an unexpected `agent_info` version.

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất bạn tìm được (the slowest successful one among the traces of the last 3 minutes of the final run):

- `trace_id`: `389e2ee43cdf2493c90f482c0b89a01c`
- Tổng thời gian: 1742.0 ms
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (1717.4 ms, 98.6%), against 22.5 ms for `agent.retrieve_context`
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T10:39:11.670051+00:00", "level": "INFO", "service": "observable-agent", "instance": "c20084d3cbb1", "event": "llm_call", "trace_id": "389e2ee43cdf2493c90f482c0b89a01c", "span_id": "8a3ff1607983becc", "request_id": "d6db1330073d", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 74, "output_tokens": 37, "cost_usd": 3.3e-05, "llm_ms": 1683.6}
```

The time is spent in the model call, not in the agent's own code.

Error trace `38b6fbbfb664e546d8b8140bb4efede6` (89.9 ms, HTTP 503): the span `chat mock-llm-small` has `error.type = upstream_unavailable` and an `exception` event, `utils.mock_llm.LLMError`, matched by this log line:

```json
{"ts": "2026-11-26T10:39:17.739434+00:00", "level": "INFO", "service": "observable-agent", "instance": "c20084d3cbb1", "event": "llm_error", "trace_id": "38b6fbbfb664e546d8b8140bb4efede6", "span_id": "1cb38d209bc79b84", "request_id": "517ed0222f66", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

The `/ask` row of `benchmark-results/scale_1_stats.csv` and `scale_3_stats.csv`:

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
| --- | --- | --- | --- | --- | --- |
| 1 | 59.76 | 190 | 250 | 1700 | 71 of 7149 |
| 3 | 59.92 | 190 | 230 | 1700 | 47 of 7117 |

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

Hardly: throughput and p50 are the same, p99 is the same, and p95 moved only from 250 to 230 ms.

- **One instance was not full.**
  80 s into the runs it used 18.8% of one CPU core (its limit is half a core); each of the three used about 7-8%.
- **The load is set by the users.**
  Each Locust user waits 0.5 to 2 s between requests, so 100 users send a nearly fixed number of requests (66 per second in total, 60 of them to `/ask`), which one instance already serves.
- **Latency comes from the model.**
  With one instance, Prometheus showed an LLM p95 of 198 ms inside an HTTP p95 of 293 ms, and the p99 of 1.7 s is the injected slow model call, which more instances cannot shorten.
  (Prometheus estimates percentiles within histogram buckets, so its p95 is higher than Locust's.)
- **The failures** are the mock model's random 503 errors, not a scaling effect.

Scaling would help only once an instance's CPU or concurrency became the limit.

**The commands as written do not test this.**
`docker compose run locust` restarts the dependencies at the compose file's 2 replicas, so both runs measured 2 instances, whatever `--scale` had set.
The runs above add `--no-deps`, and each was checked to have 1 or 3 instances running.
The first files are in `benchmark-results/as-written/`, and the readings that showed 2 instances in both are in `reports/evidence/scale_as_written.json`.

---

## 6. Kết luận

- 3 điều bạn học được về benchmark & observability:
  1. A benchmark can measure the test setup instead of the service: `localhost` added up to 2 s per connection on Windows, at concurrency 100 the delay came from outside the agent, and a scale test silently ran with the wrong number of instances.
  2. Percentiles show who is affected: with 10% slow requests the average was 365 ms while p95 was 1.7 s.
  3. Healthy infrastructure metrics say nothing about correct answers, and each metric sees only its own service: the weak v1 raised no alert, and Nginx's 504 errors never appeared in the agent's metrics.
- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?

  - Nginx (load balancer) 5xx rate and latency, plus an outside synthetic check, so errors in front of the agent are seen.
  - Accuracy from a scheduled eval, with an alert when it drops, and a retrieval miss rate.
  - A cost alert tied to the normal spend or a daily budget instead of a fixed $2 per hour.
  - An alert on p99 and on saturation (in-flight requests and CPU), and one for missing data (`absent`).
  - Alertmanager to deliver alerts to a person.
