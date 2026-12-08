# SmartFinance — prototype chương 5

Prototype nghiệp vụ ghi thu/chi cho học phần Kiến trúc phần mềm, nhóm SA.G04, Trường Đại học Mở Hà Nội.

## Chạy demo

Yêu cầu Docker Desktop ở chế độ Linux containers. Bản dựng React nằm trong `frontend/dist`.

```sh
docker compose up -d --build
```

Mở <http://127.0.0.1:18085>. Tài khoản mẫu: `demo104@smartfinance.test`, mật khẩu `Demo@12345`. Đợi dịch vụ khởi động rồi tải lại trang nếu lần truy cập đầu chưa thành công.

```sh
docker compose down
```

Lệnh dừng trên giữ nguyên dữ liệu trong volume MySQL.

## Kiến trúc và phạm vi

React → Nginx → hai Core FastAPI → MySQL 8.0; Redis lưu ngữ cảnh có phiên bản. Mã nghiệp vụ tách Router, Service và Repository.

Đã hiện thực ghi thu/chi, lọc và phân trang lịch sử, JWT, kiểm tra quyền sở hữu ví, khóa dòng, idempotency, tổng hợp tháng và cập nhật `context_version` trong cùng transaction. P13 có điểm tích hợp ghi thông báo sau commit. Chưa có chatbot, nhà cung cấp AI, chuyển khoản, Batch Service, ngân sách/mục tiêu/email đầy đủ hoặc Replica.

## Kết quả thực nghiệm ngày 07/12/2026

- Kiểm thử tích hợp: 11/11 ca đạt, có kiểm tra rollback và ghi đồng thời.
- Ba lượt đo 100 người dùng ảo, nghỉ 1 giây/lượt: 17.042 yêu cầu, không lỗi; P95 lần lượt 119,069 / 117,921 / 101,929 ms.
- 100 lần đọc ngữ cảnh sau ghi dùng đúng phiên bản; 10 lần đọc vẫn đúng khi Redis dừng.

Các kết quả chỉ áp dụng cho môi trường localhost đã công bố. Mã kiểm thử nằm trong `tests`; số liệu thô và ảnh nằm trong `evidence`. Xem `HUONG_DAN.txt` để tái lập và xem giới hạn chi tiết. Cấu hình dùng tài khoản và khóa mẫu, chỉ phục vụ demo cục bộ.

## Minh bạch hỗ trợ AI

OpenAI Codex hỗ trợ thiết kế, sinh mã, chạy kiểm thử và tổng hợp kết quả theo yêu cầu của người dùng. Nhóm cần rà soát, hiểu mã nguồn và xác nhận trách nhiệm trước khi nộp. Không gán lịch sử tác giả cho từng sinh viên khi chưa được xác nhận.
