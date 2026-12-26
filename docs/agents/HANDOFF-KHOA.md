# Bàn giao của Khoa (cập nhật 2026-12-13)

File này dành cho người làm tiếp phần việc của Khoa: Khoa ở một phiên Claude mới, hoặc Khôi trên máy và tài khoản khác.
Đọc file này trước, rồi đọc các dòng LOGBOOK 220–234.

## 1. Bắt đầu thế nào

- **Làm thẳng trên `main`** (Khoa quyết định 2026-12-13). Nhánh `v2` đã được gộp hết vào main.
- **Ưu tiên sản phẩm chạy được.** Không cần hỏi phần đó của ai. Sửa xong chỉ chạy ruff và test của phần vừa sửa, không cần thử phá trên trình duyệt trừ khi được yêu cầu.
- Mỗi lần sửa xong một việc: commit `<area>(v2-UIxx): ...`, thêm một dòng LOGBOOK ở cuối bảng (tuần **Eighth** = 13–19/12), rồi push.

```powershell
git pull origin main
```

```powershell
git log --oneline -15
```

Lệnh hay dùng:

| Việc | Lệnh |
|---|---|
| Test backend | `.venv/Scripts/python.exe -m pytest -p no:cacheprovider --deselect tests/books/test_ocr.py` (bỏ test OCR vì máy Khoa thiếu numpy) |
| Lint | `.venv/Scripts/ruff.exe check .` |
| Build giao diện | `cd frontend; npm run build` |
| Kiểm tra cú pháp JS | `node --check frontend/public/studio/api.js` |

Giao diện là một file `frontend/index.html` (UI v9). Phần nối với server nằm trong `frontend/public/studio/api.js` (`window.SMApi`).

## 2. Đã xong hôm 2026-12-13 (đã push lên main)

| Commit | Việc |
|---|---|
| `9817174`, `87b6a0c`, `7b43c8c` | Sửa 22 lỗi từ lần thử phá (9 nặng, 9 vừa, 4 nhẹ). Danh sách lỗi: Claude Doc "Thử phá StudyMate v9" |
| `9bbc229`, `a5b4388` | Gộp nhánh của Phong (`m2/v2-books-whiteboard-ux`) và Quân (`m3/uiux-fixes`) |
| `cf91cc9` | Tín chỉ: môn nhiều tín chỉ được planner ưu tiên hơn (hệ số `1 + 0,15 × (tín chỉ − 3)`, trong khoảng 0,7–1,6) |
| `26104b7` | Ngày thi khi tạo môn: ô chọn ngày, mặc định trống (trống = không tạo kỳ thi) |
| `0d8bf95` | Tài nguyên mới để trống (bỏ chữ mẫu và ghi chú AI giả), số phút thật ("<1"), thẻ gộp có tên ghép, nút Organize và Undo gọi A02 trên server |
| `394f121` | Bỏ nút Sample trong Add Material; AI soạn bài gửi đúng chủ đề và báo rõ lý do khi lỗi; ảnh được đọc ngay sau khi tải lên |
| `6bee55e` | Sao bài giảng: `ceil(số chữ / 200)` (tối đa 6) + số mũi tên liên kết (tối đa 3), từ 1 đến 10 sao; xong unit thưởng 20 % |

Các mục 1–5 ở trên **chưa được bấm thử trên trình duyệt**, chỉ mới qua test và kiểm tra cú pháp.

## 3. Còn mở

- **Bấm thử 5 mục trên** với một server có key AI thật (xem mục 4).
- **Quân sắp đẩy bản cập nhật giao diện Lecture.** Khi có, gộp vào main: `git merge origin/m3/uiux-fixes` (hoặc nhánh mới của Quân).
- **Thông báo:** nút "Đánh dấu chưa đọc" và "Xóa" chỉ lưu trên trình duyệt, vì server chưa có `POST /notifications/{id}/unread` và `DELETE /notifications/{id}`. Server chỉ xóa thông báo sau 30 ngày (NTF-03).
- **Điện thoại:** chưa có thanh tab dưới đáy màn hình khi rộng dưới `md` (AGENTS.md 7.6).
- **Organize "nối bừa":** chưa tái hiện được. Bây giờ Organize đã dùng A02 trên server, cần thử lại xem còn bị không.
- **Tài nguyên video mới** vẫn có link mẫu, vì server bắt buộc video phải có link hoặc tệp.
- **Chat trả lời câu hỏi chung không có nguồn** là đúng thiết kế CHT-07. Đổi thì phải hỏi Khôi.
- Danh sách phần giao diện chưa nối với server: `docs/v2/07 Build/UI v9 not wired.md`.

## 4. Những điều dễ nhầm

- **Server chạy thử `v9-api`** (trong `.claude/launch.json`, chỉ có trên máy Khoa) **cố tình tắt AI và tìm web**: `LLM_PROVIDER=stub`, Tavily offline, database `data/preview-v9.db`. Vì vậy ở đó "AI soạn bài" và "đọc ảnh" luôn báo lỗi. Muốn thử thật thì chạy server với `.env` có key: đã thử, soạn bài mất 33 giây, đọc ảnh mất 1,6 giây.
- **Máy Khoa chưa cài OCR** (thiếu `numpy` và `rapidocr`), nên ảnh được gửi cho AI đọc.
- **Server không tự tải lại code** khi chạy thử: sửa backend xong phải khởi động lại.
- **Không đụng `data/studymate.db`** (dữ liệu thật của Khoa) và không commit thư mục `data/`.
- **Không sửa test frozen** (`tests/<area>/test_frozen_*.py`) và thư mục `docs/v2/06 Decisions/`.
- Không được bỏ chức năng kéo-thả của lịch và môn học. Chỉ những tính năng có trong ghi chú "Removed features" của vault mới được bỏ.
