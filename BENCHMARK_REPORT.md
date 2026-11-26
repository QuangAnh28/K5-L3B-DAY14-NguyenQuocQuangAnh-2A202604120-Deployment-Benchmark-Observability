# Benchmark và observability · Day 14

**Họ tên:** Nguyễn Quốc Quang Anh · **Ngày đo:** 26/11/2026. Phần local chạy trên Windows với Python 3.11.15 trong virtualenv, một process Uvicorn mỗi phiên bản, HTTP loopback. Dữ liệu gốc nằm trong [reports](reports/).

## 1. SLO

| SLI | Ngưỡng | Cơ sở |
|---|---:|---|
| p95 của POST /ask | ≤ 500 ms | Ngưỡng mặc định của load_test.py, giới hạn thời gian chờ của 95% request thành công. |
| Error rate /ask | ≤ 2% | Ngưỡng mặc định của script, bao gồm lỗi HTTP và lỗi kết nối. |
| Accuracy sau sửa KB | 100%, 0 regression | Yêu cầu CP7 trên 23 câu cố định. |

## 2. Hiệu năng

Mỗi lần chạy 300 request sau warm-up. Latency tính trên phản hồi 200, RPS và error rate tính trên toàn bộ request.

| Concurrency | RPS | p50 ms | p95 ms | p99 ms | Error rate | SLO |
|---:|---:|---:|---:|---:|---:|---|
| 1 | 4.01 | 211.4 | 253.2 | 1699.1 | 0% | PASS |
| 10 | 34.17 | 203.4 | 254.3 | 1704.0 | 1% | PASS |
| 50 | 54.07 | 351.3 | 2652.7 | 3355.6 | 1% | FAIL |
| 100 | 34.30 | 1639.4 | 6511.0 | 7082.1 | 0% | FAIL |

Từ 50 lên 100, throughput giảm dù số request đồng thời tăng. p50 và p95 đều tăng, phù hợp với tình trạng chờ khi client/server cùng cạnh tranh tài nguyên trên một máy. Load test này đo end-to-end, chưa cô lập nguyên nhân tại CPU, scheduler hay kết nối.

| MOCK_SLOW_RATE | avg ms | p95 ms | p99 ms |
|---:|---:|---:|---:|
| 0 | 202.6 | 243.9 | 300.1 |
| 0.03 | 268.3 | 324.8 | 1719.9 |
| 0.1 | 358.1 | 1710.9 | 1742.8 |

Ba phép đo giữ concurrency 20. Ở mức 0.03, p99 phát hiện nhóm request chậm dù avg chỉ tăng 65.7 ms. Ở mức 0.1, cả p95 đã vượt một giây. Chỉ nhìn trung bình sẽ bỏ sót trải nghiệm của nhóm chờ lâu.

## 3. Chất lượng và quality gate

Eval tắt lỗi upstream mô phỏng bằng `MOCK_ERROR_RATE=0` để so sánh kiến thức. Load test ở mục 2 dùng tỷ lệ lỗi mặc định. Chi phí là USD mô phỏng theo token.

| Chỉ số | v1 | v2 gốc | v2 sửa KB |
|---|---:|---:|---:|
| Câu đúng | 1/23 | 21/23 | 23/23 |
| Accuracy | 4.35% | 91.30% | 100% |
| Avg tokens/câu | 56.8 | 109.1 | 112.2 |
| Tổng USD | 0.000400 | 0.000762 | 0.000778 |
| USD/câu đúng | 0.00039975 | 0.00003627 | 0.00003381 |
| p95 ms | 216.6 | 270.7 | 1511.3 |
| Quality gate | FAIL | PASS | PASS |

| ID | Keyword thiếu trong baseline v2 | Thay đổi |
|---|---|---|
| security-02 | token, hết hạn, chữ ký | Thêm tài liệu phân biệt JWT và API key. |
| scaling-03 | cpu, memory, custom metrics | Thêm tài liệu về chỉ số Kubernetes HPA dùng để điều chỉnh số pod. |

v2 đưa context vào prompt nên token trung bình tăng. Tổng chi phí tăng, chi phí trên mỗi câu đúng giảm. Eval cuối dùng baseline v2 gốc, đạt 23/23, không regression. p95 của 23 mẫu còn chịu ảnh hưởng của độ trễ ngẫu nhiên trong mock, nên một lần eval chưa đủ để quy mức tăng latency cho việc sửa KB.

**CI.** Chạy v2 trong job kiểm tra pull request, chờ `/health` thành công rồi chạy `python eval/run_eval.py --url http://localhost:8002 --min-accuracy 0.85 --baseline <baseline-đã-duyệt>`. Script trả mã 1 khi accuracy dưới ngưỡng hoặc khi một câu đúng trước đó trở thành sai. Đặt job làm required status check để lỗi chặn merge. Lần nghiệm thu KB dùng ngưỡng 1.0.

**Metrics 7.1.** `http_requests_total` là Counter, `agent_in_flight_requests` là Gauge và `agent_question_length_chars` là Histogram. Route template gom các URL cùng endpoint vào một nhãn. Giá trị `unmatched` gom URL lạ, tránh tạo thêm time series cho từng đường dẫn.

## 4. Quan sát stack

Kết quả promtool: SUCCESS.

Với 30 users, Prometheus ghi nhận p95 khoảng 517 ms và avg 273 ms. Hai instance nhận lần lượt 8.82 và 8.80 req/s, gần như cân bằng. Input khoảng 1355 token/s và output khoảng 709 token/s. Prompt v2 có context retrieval nên input dài hơn.
- `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{job="agent", route="/ask"}[1m])))` → 0.5171875000000026
- `sum(rate(http_request_duration_seconds_sum{job="agent", route="/ask"}[1m])) / sum(rate(http_request_duration_seconds_count{job="agent", route="/ask"}[1m]))` → 0.27266763431162505
- `histogram_quantile(0.95, sum by (le, model) (rate(llm_request_duration_seconds_bucket{job="agent"}[1m])))` → 0.19892391304347823
- `sum by (type) (rate(llm_tokens_total{job="agent"}[1m]))` → 1354.7958905355033, 709.0826438767161
- `sum by (instance) (rate(http_requests_total{job="agent", route="/ask"}[1m]))` → 8.818983543958543, 8.800800072733885

Nginx trả 404 tại /metrics. Prometheus scrape trực tiếp trong mạng nội bộ. Context retrieval góp phần làm tăng input tokens.

Trong lúc Locust duy trì 30 users, A tăng MOCK_ERROR_RATE lên 0.2 và B tăng MOCK_SLOW_RATE lên 0.3. Panel Error rate phản ánh lỗi upstream, panel p95 phản ánh độ trễ. Hai thay đổi được áp dụng cùng lúc để ghi nhận hai cảnh báo trong một ảnh.
- AgentHighErrorRate: 96.6 giây từ khi đổi cấu hình đến lúc quan sát firing.
- AgentHighLatencyP95: 153.8 giây từ khi đổi cấu hình đến lúc quan sát firing.

Cảnh báo chi phí đã firing từ trước lúc thay đổi A/B nên không tính thời gian phát hiện cho thí nghiệm này.

Khi đổi sang v1, cần eval định kỳ để phát hiện suy giảm chất lượng. HTTP latency và error rate không đo câu trả lời đúng sai.

Trace slow `547ed87a1a54450d8f6d6de593d22b8b`, tổng 1727.244 ms, span `chat mock-llm-small` 1698.842 ms (98.4%).
~~~json
{"ts": "2026-11-26T13:54:02.492687+00:00", "level": "INFO", "service": "observable-agent", "instance": "491b9c5bef07", "event": "llm_call", "trace_id": "547ed87a1a54450d8f6d6de593d22b8b", "span_id": "916edd844413f108", "request_id": "4911fb099f69", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 4.7e-05, "llm_ms": 1697.7}
~~~

Trace error `91e26c4bbbafd48dd689c3955eff6890`, tổng 123.82 ms, span `chat mock-llm-small` 81.561 ms (65.9%).
~~~json
{"ts": "2026-11-26T13:51:08.937356+00:00", "level": "INFO", "service": "observable-agent", "instance": "bf4a7ef45a4a", "event": "llm_error", "trace_id": "91e26c4bbbafd48dd689c3955eff6890", "span_id": "3dd3ccbf5e576020", "request_id": "bec99f4c8a47", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
~~~
- [grafana-dashboard](screenshots/grafana-dashboard.png)
- [jaeger-slow-trace](screenshots/jaeger-slow-trace.png)
- [jaeger-error-trace](screenshots/jaeger-error-trace.png)
- [prometheus-alert-firing](screenshots/prometheus-alert-firing.png)

## 5. Scaling

Locust headless chạy 100 users, ramp-up 10 trong 2 phút mỗi lần. Bảng dùng dòng POST /ask của hai CSV.

| Instance | RPS | p50 ms | p95 ms | p99 ms | Failures |
|---:|---:|---:|---:|---:|---:|
| 1 | 35.07 | 840 | 3700 | 6200 | 289/4156 (6.95%) |
| 3 | 34.62 | 800 | 3700 | 5000 | 46/4105 (1.12%) |

Với 3 instance, p95 vẫn là 3700 ms và RPS gần như giữ nguyên. p99 giảm từ 6200 xuống 5000 ms, tỷ lệ lỗi giảm từ 6.95% còn 1.12%. Phép đo end-to-end chưa cô lập được nguồn gây p95 cao.

## 6. Kết luận

1. Concurrency cao hơn có thể khiến throughput giảm khi hệ thống đã bão hòa.
2. Nhóm request chậm xuất hiện rõ trên p99 trước khi ảnh hưởng mạnh đến p95.
3. Chi phí trên mỗi câu đúng phản ánh lợi ích của retrieval tốt hơn chỉ nhìn tổng chi phí.

Để vận hành thật, nên theo dõi thêm tỷ lệ lỗi ngay tại Nginx và chạy eval định kỳ trên mẫu câu hỏi đại diện để phát hiện suy giảm chất lượng.
