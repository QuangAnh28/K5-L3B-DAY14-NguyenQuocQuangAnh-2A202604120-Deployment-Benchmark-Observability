# Deployment · Railway

Ứng dụng được đóng gói từ `06-lab-complete/`. Railway báo deployment SUCCESS. URL public [agent-production-5f8d39e3.up.railway.app](https://agent-production-5f8d39e3.up.railway.app).

## Cấu hình

Railway đọc `railway.toml`, build Dockerfile và thăm dò `/health`. Agent cần `REDIS_URL` tham chiếu Redis nội bộ, `AGENT_API_KEY` đặt trên nền tảng, `ENVIRONMENT=production`, `RATE_LIMIT_PER_MINUTE=10`, `MONTHLY_BUDGET_USD=10`. Uvicorn dùng `PORT` của Railway. Không công bố giá trị key hoặc chuỗi kết nối.

## Tự kiểm tra từ máy ngoài

Đặt `BASE` và `AGENT_API_KEY` trong terminal riêng. Mã HTTP mong đợi lần lượt là 200, 200, 401, 200.

```bash
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'
```

Kết quả HTTP public thực tế theo thứ tự trên: **200 / 200 / 401 / 200**.

- [Readiness public](screenshots/running.png)

- [Kết quả bốn phép thử HTTP](screenshots/test.png)

- [Dashboard Railway với agent và Redis Online](screenshots/dashboard.png)
