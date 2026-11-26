# ELV Planner

Web phân tích bản vẽ nhà (DXF/DWG/PDF/ảnh) để đề xuất camera, wifi, đầu node, tủ rack, đi dây và bóc vật tư.

## Cách làm việc với người dùng
- Trả lời bằng tiếng Việt có dấu.
- Trình bày phương án trước, chờ người dùng đồng ý rồi mới sửa code. Người dùng nói "chỉ trả lời / không làm gì" thì không sửa file.
- Không bao giờ lưu đè bản vẽ gốc của người dùng. Khi vẽ trên AutoCAD chỉ dùng layer riêng `ELV-*`.
- Mọi ngưỡng để trong `backend/app/config/rules.json`, giá trị tự đặt ghi `"assumed": true`. Không viết số cứng trong code.

## Cấu trúc
- `backend/app/analysis/`: đọc DXF (`dxf_reader.py`), DWG (`converters.py`), ảnh/PDF bằng Claude (`vision.py`), đơn vị và tỉ lệ (`units.py`).
- `backend/app/design/`: camera (`cameras.py`), wifi (`wifi.py`), rack (`rack.py`), tổng hợp phương án (`proposal.py`).
- `backend/app/cabling/`: đồ thị và Dijkstra (`graph.py`), làn dây (`routes.py`), chiều dài (`lengths.py`), TIA (`tia.py`), xếp thùng (`bins.py`), vật tư (`bom.py`).
- `backend/app/export/`: DXF, Excel, PDF.
- `frontend/`: React + TypeScript, wizard 5 bước.
- Tiến độ: `PROGRESS.md`. Giả định: `ASSUMPTIONS.md`.

## Lệnh
- Test backend: `cd backend` rồi `..\.venv\Scripts\python.exe -m pytest` (khoảng 6–7 phút).
- Chạy backend: `cd backend` rồi `..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
- Frontend: `cd frontend` rồi `npm run dev` / `npm run build` / `npm run typecheck`.

## Bối cảnh thuật toán
Trước khi sửa `design/`, `cabling/` hoặc `analysis/vision.py`, đọc `docs/BOI-CANH-THUAT-TOAN.md`. File này có quy trình chuẩn đã làm tay, số liệu kiểm chứng (nhà 1 tầng, showroom VinFast) và danh sách việc còn thiếu (đầu node, ưu tiên hành lang, bắt dính trục).
