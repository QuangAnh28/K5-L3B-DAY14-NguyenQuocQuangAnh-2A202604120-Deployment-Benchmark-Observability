# Day 14 · Kết quả thực hành

## Part 1 · Localhost và production

Trong `01-localhost-vs-production/develop/app.py`, dòng 17 gán key trong source, dòng kế tiếp chứa thông tin kết nối DB. Các vấn đề khác gồm bật debug cố định, ghi key ra stdout, thiếu liveness probe, bind vào localhost, cố định cổng 8000 và bật reload. Khi đổi máy hoặc đổi môi trường, các giá trị này buộc phải sửa code. Khi log được tập trung, bí mật ghi ra stdout sẽ đi theo log.

| Đặc điểm | Develop | Production và ý nghĩa |
|---|---|---|
| Cấu hình | Hằng trong module | `production/config.py:27` đọc key từ env, dòng 18 đọc port. Cùng một image nhận cấu hình riêng khi deploy. |
| Health | Chỉ có route trang chủ và hỏi đáp | `production/app.py:135` khai báo `/health` để nền tảng kiểm tra process. |
| Log | `print` cả câu hỏi và key | Bản production ghi sự kiện request bằng logging và JSON để lọc theo trường. Một số thông điệp vòng đời ở ví dụ này vẫn là text. |
| Shutdown | Bản develop chưa có xử lý vòng đời | Bản production có lifespan và xử lý tín hiệu. Khi tắt service cần cho request đang chạy hoàn tất và thu hồi tài nguyên. |

Kết quả gọi HTTP thật với `POST /ask?question=Hello` trên bản develop:

```text
200 {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

## Part 2 · Docker

1. Dockerfile develop chọn `python:3.11`, cung cấp hệ điều hành và Python cho tiến trình trong container.
2. `WORKDIR /app` đặt thư mục hiện hành cho các lệnh build tiếp theo và cho tiến trình khi khởi động.
3. Chép requirements trước rồi cài dependency cho phép tái sử dụng layer này khi chỉ sửa code.
4. `ENTRYPOINT` xác định chương trình được gọi, `CMD` cung cấp lệnh hoặc đối số mặc định. Đối số sau tên image trong `docker run` thay thế CMD.

Dockerfile production cài công cụ build và Python dependencies ở builder. Runtime slim chỉ nhận kết quả cài đặt, code cần chạy và chạy dưới user non-root. Cả hai lần build dùng context ở gốc repo.

Kết quả đo kích thước image thực tế (`docker images` / `docker inspect`):
- `my-agent:develop`: content size `426 MB` (`426,319,562` bytes; disk usage `1.67 GB`)
- `my-agent:advanced`: content size `57.4 MB` (`57,409,395` bytes; disk usage `240 MB`)
- Giảm khoảng `86.5%` content size (hoặc `85.6%` theo disk usage).

Kết quả test container bản develop (`POST /ask?question=What%20is%20Docker%3F` qua port `18002`):

```text
HTTP/1.1 200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

```text
Client → Nginx :80 → agent :8000
                      ├── REDIS_URL → redis :6379
                      └── QDRANT_URL → qdrant :6333
```

Docker Images hiển thị develop 1.67 GB và advanced 240 MB, giảm khoảng 85.6% theo số hiển thị. Container develop trả 200 cho POST /ask?question=Hello.

Hai đường cuối biểu diễn cấu hình kết nối và phụ thuộc Compose. Agent mẫu gọi mock LLM.

Kết quả test stack `02-docker/production/` qua Nginx (`http://127.0.0.1`):

```text
GET /health → 200 {"status":"ok","uptime_seconds":2123.9,"version":"2.0.0","timestamp":"2026-11-26T08:39:15.557045"}
POST /ask   → 200 {"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

Kết quả kiểm qua Nginx Part 2: GET /health → 200, POST /ask → 200.

## Part 3 · Cloud

Nền tảng được chọn là Railway. Agent chạy tại [URL public Railway](https://agent-production-5f8d39e3.up.railway.app). Bốn kết quả HTTP public lần lượt là 200, 200, 401, 200. [Lệnh kiểm tra](DEPLOYMENT.md)

**So sánh cấu hình.** Ví dụ Railway trong Part 3 đặt builder Nixpacks, lệnh start, timeout cho health check và chính sách restart. File Railway của agent Part 6 dùng `DOCKERFILE`, để lệnh trong image nhận `PORT`. Biến môi trường của agent và kết nối Redis được đặt trên Railway. Blueprint mẫu của Render mô tả cả web service và Redis trong danh sách `services`, có region, plan, build/start command và cách cấp secret qua `sync: false` hoặc `generateValue`. Cả hai chỉ đến `/health`.

**Cloud Run, Exercise 3.3.** Cloud Build khai báo bước cài dependencies và chạy pytest. Tiếp theo pipeline build image với tag commit SHA và latest, rồi push cả hai tag vào Container Registry. Bước deploy dùng image theo SHA để cập nhật Cloud Run ở asia-southeast1. Manifest service mô tả giới hạn tài nguyên, autoscaling, biến môi trường, secret và probe của container.

## Part 4 · API security

Bản develop lấy `X-API-Key` trong dependency. Thiếu key trả 401, sai key trả 403. Có thể thay key trên môi trường của service, khởi động lại service và cập nhật client. Bản production đổi tài khoản demo tại `POST /auth/token` lấy JWT. Client gửi bearer token, server xác minh chữ ký và hạn dùng rồi chọn limiter theo role.

Trích output `curl -i` thực tế của ba phép thử, chỉ giữ status, body và các header liên quan:

```text
HTTP/1.1 401 Unauthorized
{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

HTTP/1.1 200 OK
{"question":"What is Docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}

HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Lần gọi thứ 11 bằng tài khoản student bị chặn. Limiter mẫu giữ timestamp theo username trong deque, loại timestamp quá 60 giây trước khi quyết định. Admin có ngưỡng riêng 100 request/phút. Bộ đếm trong RAM của Part 4 chỉ dùng chung trong một process.

**Cost guard 4.4.** Với hạn mức 10 USD/tháng/user, khóa Redis phải chứa user và tháng UTC. Trước khi gọi LLM, kiểm tổng chi và giữ chỗ cho request bằng một thao tác nguyên tử. Sau khi có số token, quyết toán theo giá input/output và trả lại phần dư. Tháng mới dùng khóa mới. Rate limit chặn tải đột biến ngay cả với request rẻ, còn cost guard chặn việc tích lũy chi phí của nhiều request hợp lệ.

## Part 5 · Scaling và reliability

Liveness cho biết process còn sống. Readiness cho biết instance có thể nhận traffic. Khi Redis mất kết nối, agent Part 6 vẫn trả 200 cho liveness và trả 503 cho readiness. Khi tắt agent, Uvicorn dừng nhận kết nối mới, chờ request đang xử lý rồi chạy phần cleanup của lifespan.

Nginx chuyển request tới các instance. Mỗi instance có bộ nhớ riêng, vì vậy lịch sử trong RAM sẽ phụ thuộc instance nhận request tiếp theo. Bản production của Part 5 dùng cùng Redis và session ID cho `POST /chat` và đọc history.

Kết quả chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` và `python test_stateless.py` trong `05-scaling-reliability/production/`:

```text
Session ID: 648f1be7-3481-44d9-9fb7-d4482e30787f
Request 1: [instance-8aeb37]
Request 2: [instance-6fb2ca]
Request 3: [instance-bfc7d3]
Request 4: [instance-8aeb37]
Request 5: [instance-6fb2ca]
Total requests: 5
Instances used: {'instance-8aeb37', 'instance-6fb2ca', 'instance-bfc7d3'}
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

Giải thích: Nginx chia 5 request luân phiên qua cả 3 instance (`instance-8aeb37`, `instance-6fb2ca`, `instance-bfc7d3`), nhưng vì lịch sử hội thoại được lưu chung trên Redis theo `session_id` nên khi đọc `GET /chat/{session_id}/history` vẫn còn nguyên đủ 10 message (5 câu hỏi + 5 câu trả lời).

Kết quả test_stateless.py qua Nginx ghi nhận 5 request qua 3 instance, session giữ đủ 10 tin nhắn trong Redis.

## Part 6 · Checklist

Kết quả chạy script gốc trên Ubuntu WSL2 với Docker Desktop.

~~~text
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
  Result: 12/12 tiêu chí đạt · 41/41 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
~~~

## AI log

| Yêu cầu gửi AI | Hỗ trợ và kiểm tra do AI thực hiện |
|---|---|
| Đọc đề, phân tích phần thiếu, chọn nền tảng | Codex đối chiếu source, hướng dẫn K5 và rubric, xác định các TODO và so sánh Railway/Render. |
| Hỗ trợ bài lab | Hướng dẫn triển khai Part 6, histogram, các phép thử được ghi trong bài. |

