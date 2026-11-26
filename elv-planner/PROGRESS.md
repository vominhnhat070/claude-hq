# Tiến độ ELV Planner

Cập nhật lần cuối: 2026-11-20. Đã xong: giai đoạn A (backend nền tảng), giai đoạn B (backend đọc bản vẽ và tích hợp giao diện bước 1-2), giai đoạn C phần backend (camera, wifi có bổ sung AP, rack, đề xuất phương án; xem mục Giai đoạn C). Còn lại: đường cáp và thùng cáp, NVR, giao diện giai đoạn C-D, xuất kết quả E, triển khai F. Giai đoạn A khi QA đạt: 156 test, coverage 95%.

Tên và phạm vi giai đoạn B–F là cách hiểu thông thường của dự án, cần đối chiếu với kế hoạch tổng của Orchestrator.

## Giai đoạn A: backend (nền tảng, xác thực, API, CSDL)

### Xong

- [x] `backend/requirements.txt` ghim phiên bản, môi trường `.venv` cài và kiểm tra được.
- [x] `app/settings.py`: đọc `.env`. `SECRET_KEY` bắt buộc trong mọi môi trường (tối thiểu 32 ký tự). `ENV=test` bắt buộc `COOKIE_SECURE=false` và `DOMAIN=localhost`. `CORS_ORIGINS` không nhận `*`, chỉ nhận `https://` (và `http://localhost` khi development/test). Mặc định `claude-opus-5-5`.
- [x] `app/main.py`: FastAPI, `/api/health`, phục vụ `frontend/dist` tại `/` (có fallback SPA), CORS theo `DOMAIN`, header bảo mật (CSP, X-Frame-Options DENY, nosniff, Referrer-Policy, HSTS khi HTTPS), giới hạn tốc độ slowapi, log JSON, giới hạn kích thước body và độ sâu JSON.
- [x] CSDL SQLAlchemy 2 theo `db_models.md` (users, projects, project_versions, ai_usage, ai_quota_daily, login_attempts, audit), SQLite có WAL và khóa ngoại, PostgreSQL qua `DATABASE_URL`.
- [x] Migration Alembic `0001_schema_ban_dau` và `0002_session_version_va_han_muc_ai` (cột `users.session_version`, bảng `ai_quota_daily`). Chạy tự động khi khởi động app. Test kiểm tra schema khớp model và downgrade/upgrade.
- [x] Lớp xác thực `app/auth/` với interface `AuthProvider` và `LocalProvider`. Mật khẩu Argon2id.
- [x] Khóa tạm đăng nhập hai lớp: theo cặp (tài khoản, IP) 5 lần/15 phút, và theo tài khoản (mọi IP) 20 lần/60 phút. Thời gian cấu hình được, thông báo lấy đúng số phút từ cấu hình.
- [x] Thu hồi phiên phía server: token mang `session_version`. Đăng xuất, đổi mật khẩu, khóa tài khoản hoặc đổi vai trò đều vô hiệu hóa token cũ. Cookie là `__Host-elv_session` khi `COOKIE_SECURE=true`, còn lại `elv_session`.
- [x] Cookie phiên HttpOnly, SameSite=Lax, Secure khi HTTPS. CSRF double-submit. Kiểm tra Origin cho mọi thay đổi và riêng cho đăng nhập.
- [x] Tin cậy proxy: Caddy ghi đè `X-Forwarded-For` (`header_up`), uvicorn chỉ tin IP cố định của Caddy (172.30.10.10). Đã bỏ `FORWARDED_ALLOW_IPS="*"`. Có test mô phỏng (`test_proxy_trust.py`).
- [x] Hạn mức AI chống race: bộ đếm `ai_quota_daily` tăng bằng UPDATE có điều kiện. Có test 30 luồng đồng thời (không vượt hạn mức).
- [x] Giới hạn số phiên bản giữ lại mỗi dự án (mặc định 50, cấu hình được). Xóa bản cũ nhất, không xóa bản hiện tại.
- [x] Xóa file dự án chỉ sau khi commit. Dọn file quá hạn bọc OSError từng file, một file lỗi không dừng cả đợt.
- [x] Tác vụ định kỳ mỗi giờ (`services/maintenance.py`): dọn file quá hạn và lượt đăng nhập cũ.
- [x] `python -m app.create_admin` dùng cùng quy tắc tên đăng nhập với API (`clean_username`), không có mật khẩu mặc định.
- [x] API theo hợp đồng: auth (login, logout, me), projects (list, create, get, put, delete, duplicate, versions, restore, delete files), admin (users list, create, patch).
- [x] Lỗi trả `{"detail": "..."}` tiếng Việt đúng mã HTTP. Người dùng khác nhận 404 khi truy cập dự án không phải của mình.
- [x] Validate plan, design và form_inputs bằng jsonschema theo `schemas/`.
- [x] `.env.example` đầy đủ chú thích tiếng Việt. `.gitignore` chặn `.env`, `data/`, `.venv/`, `*.pem`, `*.key`, `*.dump`, `*.bak`.
- [x] `docker-compose.yml`: mạng `elvnet` subnet cố định, IP cố định cho Caddy và app, caddy chỉ có biến `DOMAIN`, `cap_drop ALL`, `no-new-privileges`, `pids_limit`, app `read_only` với tmpfs `/tmp`, healthcheck cho Caddy. Ghi chú ghim digest trong `DEPLOY.md`.
- [x] `deploy/Caddyfile` (tls internal, `header_up X-Forwarded-For {remote_host}`).
- [x] Test pytest (156 test): đăng nhập, khóa, thu hồi phiên, CSRF, Origin, phân quyền, CRUD dự án, phiên bản và khôi phục, giới hạn phiên bản, validate schema, admin, dọn file, cấu hình, log không chứa mật khẩu, hạn mức AI, proxy tin cậy, cấu hình triển khai (văn bản), migration.

### Đang làm

- [ ] Giao diện (`frontend/`) do agent khác viết song song theo hợp đồng API. Backend đã phục vụ `frontend/dist` nếu có.

### Còn lại

- [ ] Kiểm chứng Docker trên máy có Docker: build, healthcheck của Caddy (wget trên image Alpine), `tls internal`, và kịch bản 20 lần sai với X-Forwarded-For (DEPLOY.md mục 5). Mọi thay đổi triển khai trong đợt này chưa chạy thật.
- [ ] Endpoint tải lên file (DXF, PDF, ảnh). Giới hạn `UPLOAD_MAX_MB` đã có ở middleware, chưa có nơi ghi file.
- [ ] Endpoint AI (trích xuất mặt bằng bằng Claude) dùng `ai_quota.consume`. Hạn mức đã có.
- [ ] Đăng nhập SSO hoặc LDAP qua `AuthProvider` mới.
- [ ] Gọi thật `claude-opus-5-5` để xác nhận model và chi phí.
- [ ] Ghi chú cho người vận hành: sau khi nâng cấp lên migration 0002, mọi phiên cũ sẽ hết hiệu lực và người dùng phải đăng nhập lại.

## Giai đoạn B: nhập mặt bằng (DXF, PDF, ảnh) - backend

### Xong

- [x] Mục 0: CORS cho `http://127.0.0.1:<cổng>` cùng quy tắc như localhost, chỉ khi `development` và `test`. Test trong `test_settings.py`.
- [x] Quy đổi đơn vị và tỉ lệ (`app/analysis/units.py`): INSUNITS -> mm, đoán đơn vị khi INSUNITS = 0, loại ngoại lai bằng MAD, tỉ lệ pixel -> mm và độ phân tán. Test viết trước (`test_units.py`).
- [x] Phân loại loại phòng tiếng Việt có/không dấu (`room_types.py`, `test_room_types.py`).
- [x] Đọc DXF bằng ezdxf (`app/analysis/dxf_reader.py`): tường (polyline, cặp nét song song, nét đơn có độ dày mặc định giả định), cửa (cung ARC, khối, bộ 3 nét cửa sổ), nhãn phòng, sân, cầu thang, DIMENSION, tách tầng theo tiêu đề, dựng phòng bằng loang trên lưới 50 mm kèm nửa độ dày tường. Hai DXF mẫu đọc lại khớp `*.plan.json`: số phòng và tên đúng, diện tích lệch tối đa 2.6% (ngưỡng 5%). Test trong `test_dxf_reader.py`.
- [x] Tải lên `POST /api/projects/{id}/upload` (`routers/analysis.py`, `services/upload_checks.py`): đuôi, magic bytes, không tin Content-Type, giới hạn kích thước (413), tên ngẫu nhiên, làm sạch tên file, chỉ chủ dự án và admin, ảnh bom bị từ chối (giới hạn điểm ảnh), PDF tối đa 5 trang, DXF giới hạn thực thể, file hỏng bị từ chối. Test trong `test_upload_api.py`.
- [x] Tiến trình con cho file không tin cậy (`analysis/sandbox.py`, `analysis/worker.py`): `python -I`, timeout, môi trường tối thiểu, RLIMIT_AS trên Linux. Trên Windows chỉ có timeout (ASSUMPTIONS.md mục 8).
- [x] DWG (`analysis/converters.py`): ODA File Converter (`ODA_CONVERTER_PATH`) hoặc dwg2dxf trên PATH. Không có công cụ thì trả 422 tiếng Việt hướng dẫn cài cả hai cách.
- [x] PDF: pypdfium2 trong tiến trình con, kiểm tra số trang, render trang đầu làm xem trước, render trang phân tích khi chạy thật.
- [x] Nhận diện ảnh và PDF bằng Claude (`analysis/vision.py`): ô cắt có chồng lấn cho ảnh lớn (giữ độ phân giải gốc), prompt chống tiêm lệnh, parse JSON an toàn, kiểm tra lại số liệu, tỉ lệ từ số đo, lỗi model 502 tiếng Việt gợi ý claude-sonnet-5-5, không ghi khóa và nội dung ảnh vào log. Test với client giả, không gọi mạng (`test_vision.py`).
- [x] Hạn mức AI: trừ một lượt khi gọi thật, hết lượt thì 429 tiếng Việt. Chế độ mô phỏng (khi CLAUDE_API_KEY trống, ELV_MOCK_AI=1, hoặc có tham số `mock`) trả dữ liệu từ `samples/`, `source = "mock"`, không trừ hạn mức.
- [x] `POST /api/projects/{id}/analyze`: trả plan, warnings, source, scale, ai_calls_remaining_today. Không tự lưu đè mặt bằng.
- [x] `GET /api/projects/{id}/files/{file_id}/preview`: PNG với CSP `default-src 'none'`, `nosniff`.
- [x] `POST /api/plan/validate`: lỗi schema, tường chưa khép phòng, cửa ngoài tường, cửa không có tường, diện tích lệch (`services/plan_check.py`).
- [x] Test pytest cho toàn bộ phần trên (kết quả bên dưới).

### Còn lại và chưa kiểm chứng

- [ ] Chưa gọi Claude API thật. Tên model `claude-opus-5-5` chưa được xác nhận bằng lệnh gọi thật.
- [ ] Chưa thử DWG thật (không có ODA File Converter hoặc dwg2dxf trên máy này). Chỉ kiểm tra nhánh báo thiếu công cụ và nhánh gọi công cụ bằng giả lập.
- [ ] Chưa thử DXF do AutoCAD xuất. Hai mẫu đọc được là file do `samples/make_samples.py` (ezdxf) sinh ra, có cấu trúc đều đặn.
- [ ] Chưa thử ảnh và PDF thật (chỉ ảnh và PDF tổng hợp trong test).
- [ ] Trên Windows, tiến trình con không có giới hạn bộ nhớ (chỉ có timeout).
- [x] Chế độ mô phỏng trong Docker: `.dockerignore` và Dockerfile đã đưa `samples/*.plan.json` vào image. Chỉ kiểm tra bằng văn bản, chưa build image thật.
- [ ] Thuật toán phòng DXF giả định tường khép kín quanh phòng (cửa coi là vách kín khi đóng). Bản vẽ có cấu trúc khác (tường không nối, lớp lạ) sẽ rơi về hình chữ nhật quanh nhãn và cần xác nhận.
- [ ] Số phòng, tường và cửa trong bản vẽ thật chưa được so với bản vẽ gốc.

### Kết quả kiểm thử

- Lệnh: `cd backend` rồi `..\.venv\Scripts\python.exe -m pytest` (pytest.ini có sẵn coverage).
- Kết quả: **328 passed**, coverage tổng **94%** (giai đoạn A: 156 test, 95%).
- Coverage module mới: `dxf_reader.py` 90%, `vision.py` 95%, `units.py` 100%, `room_types.py` 100%, `routers/analysis.py` 94%, `services/plan_check.py` 96%, `services/upload_checks.py` 98%, `analysis/converters.py` 98%, `analysis/worker.py` 94%, `analysis/sandbox.py` 86%.
- Ghi chú đo: tác vụ worker được test gọi trực tiếp trong tiến trình (để coverage đo được). Đường đi qua tiến trình con thật được kiểm tra qua `run_worker` có giả lập `subprocess` và qua các test API tải lên/phân tích chạy worker thật.

## Giai đoạn B: nhập mặt bằng - giao diện

- [x] Tải lên, xem trước nền mờ, chỉnh mặt bằng và xác nhận các mục cần xác nhận. Nối với backend thật ở đợt tích hợp (xem bên dưới).

## Giai đoạn C: thuật toán thiết kế ELV

### Xong (backend, đã kiểm thử)

- [x] Wifi bổ sung AP cho vùng chưa phủ (`wifi.py`, ASSUMPTIONS.md mục 11): sau AP theo diện tích và phòng kín, thêm AP tham lam đến khi phủ đủ `coverage_target_pct` (95%) hoặc chạm `max_ap_per_floor` (8 AP mỗi tầng). Khoảng cách tối thiểu `min_ap_gap_m` (5 m, giả định). Phòng kín không nhận AP bổ sung. Ưu tiên ứng viên hành lang khi còn phòng ngủ chưa phủ. Lý do AP ghi rõ phòng nhận sóng. Test trong `test_design_wifi.py` (phủ đủ trên hai mẫu, trần, khoảng cách, không trùng vị trí, phòng kín, lý do, tất định, ưu tiên hành lang).
- [x] Mục 0 giai đoạn B: DXF không có phòng nào đọc được thì analyze trả 422 "Không tìm thấy phòng nào trong bản vẽ". Mô phỏng không bị ảnh hưởng. Test `test_analyze_no_rooms.py`.
- [x] `app/design/geometry.py`: đa giác, tâm, diện tích, điểm trong đa giác, khoảng cách, tường cắt, quạt nhìn, đường nhìn bị tường chắn, phần trăm phủ, đa giác quạt cắt bởi tường.
- [x] `app/design/cameras.py`: camera theo quy tắc (lối vào/ra, hành lang, khu tài sản, phòng chung, ngoài trời, mật độ). Ràng buộc cứng phòng cấm theo hình học.
- [x] `app/design/wifi.py`: AP theo diện tích và số người, phòng kín 1 AP, suy hao qua tường, nhiều tầng.
- [x] `app/design/rack.py`: rack chỉ định hoặc đề xuất theo tổng dây ngắn nhất, trục đứng, mặc định tầng thấp nhất.
- [x] `app/design/proposal.py`: phương án (mã thiết bị, fov, coverage, lý do, assumptions), `validate_devices`, cảnh báo TIA 90 m.
- [x] API: `POST /api/projects/{id}/proposal` (409 khi chưa có mặt bằng), `POST /api/projects/{id}/proposal/validate`, và `PUT /api/projects/{id}` với `design` bị 422 khi camera vi phạm ràng buộc cứng.
- [x] Khóa mới trong `rules.json` và `rules.schema.json`, mỗi khóa có `source` và `assumed`. `design.schema.json` cập nhật hình dạng thiết bị.
- [x] Kiểm thử: test hình học, quy tắc, ràng buộc cứng (WC, phòng ngủ tầng 2, sát ranh giới 1 mm, phòng thay đồ, room_id sai, tường, ngoài mặt bằng), tất định, API, hai mẫu.

### Đang làm

- [ ] Đường cáp (`backend/app/cabling`): do agent khác làm song song, không thuộc phần đã kiểm thử ở đây. Mục này chưa có kết quả trong tài liệu này.

### Còn lại (giai đoạn C)

- [ ] Tuyến cáp hình sao thật, kiểm TIA 90 m trên tuyến đi thật, tách điện 200 mm, phân bổ thùng 305 m (đang làm bởi agent khác, xem trên).
- [ ] NVR và ổ cứng theo số kênh và số ngày lưu.
- [ ] Giao diện dùng API đề xuất (xem mục Frontend bên dưới).

### Chưa kiểm chứng (giai đoạn C)

- Wifi: số AP bổ sung phụ thuộc hệ số suy hao tường (giả định, chưa đo) và khoảng cách tối thiểu 5 m (giả định). Với giả định hiện tại, nhà ở 95 m² cần 5 AP để đạt 95%. Cần đo tín hiệu thực tế trước khi tin con số này.
- Camera: góc và tầm là giá trị của brief; hệ số mật độ theo mức an ninh là giả định. Chưa đối chiếu với thiết bị thật.
- Chiều dài dây là ước lượng Manhattan, không đi trong tường thực tế.
- Hiệu năng: tính trên mặt bằng nhiều tường (hàng nghìn) chưa đo. Mẫu nhỏ chạy trong vài giây.
- Hình dạng `devices` trong `design.schema.json` đổi sang hợp đồng đề xuất. Chưa có dữ liệu thật nên không cần migration.

### Frontend giai đoạn C (còn lại)

- [ ] Giao diện chưa dùng API đề xuất. Cần: nút đề xuất, hiển thị theo tầng, kéo thả với `validate`, nút "Áp dụng" gọi `PUT design` (có thể bị 422). Thuộc `frontend/`, không có trong đợt backend này.

## Giai đoạn D: giao diện (còn lại)

- [ ] Đăng nhập, danh sách dự án, chỉnh sửa mặt bằng, xem thiết kế (frontend, do agent khác viết).
- [ ] Hiển thị và chỉnh phương án đề xuất theo tầng (phụ thuộc giai đoạn C frontend ở trên).

## Giai đoạn E: xuất kết quả (backend)

Chi tiết hợp đồng: DATA.md mục 13. Quyết định và giả định: ASSUMPTIONS.md mục 13. Font và nguồn: ASSETS.md.

### Xong

- [x] `GET` hoặc `POST /api/projects/{id}/export/{dxf,xlsx,pdf}` và `GET /export/summary` (`routers/export.py`, đăng ký trong `main.py`). Chỉ chủ và admin (404 cho người khác), CSRF cho POST, 409 tiếng Việt khi thiếu mặt bằng, thiết bị, rack.
- [x] Mô hình xuất dùng chung (`export/model.py`): plan và design đã lưu, gọi `compute_cabling` (không sửa `cabling/`), sửa tay đã lưu được giữ.
- [x] DXF (`export/dxf.py`, ezdxf R2010, INSUNITS=4, UTF-8): layer `ELV-CAMERA`, `ELV-WIFI`, `ELV-RACK`, `ELV-CAP CAMERA`, `ELV-CAP WIFI`, `ELV-FOV` (nét đứt) đúng tên yêu cầu, và layer mặt bằng `MB-*`. Block thiết bị, FOV cắt theo tường, vòng phủ AP mờ, tuyến cáp theo tầng có nhãn, nhiều tầng dịch ngang, khung tên và chú giải, hướng Bắc. Tùy chọn `layer_style=underscore`.
- [x] Excel (`export/xlsx.py`, openpyxl): sheet `Tổng hợp`, `Chi tiết tuyến cáp`, `Xếp thùng`. Cột tổng là công thức `=(F+G+H)*(1+I)`, cột làm tròn 0,1 m là `=ROUNDUP(ROUND(J,6),1)`. Dung lượng ổ có công thức (TB thập phân và TiB x 0,9095). Freeze pane, A4 ngang, định dạng số.
- [x] PDF (`export/pdf.py`, reportlab, A3 ngang): mỗi tầng một trang mặt bằng vector (tường, cửa, tên và diện tích phòng, camera và FOV nét đứt, AP và vùng phủ, rack, tuyến cáp màu), bảng số liệu, cảnh báo, ghi chú. Khung tên: dự án, địa chỉ, người lập, ngày, tầng, tỉ lệ tự chọn, số tờ. Nhà một tầng 2 trang.
- [x] Font DejaVu Sans nhúng subset (`backend/app/assets/fonts/`, nguồn và băm trong ASSETS.md). Không thêm thư viện vào `requirements.txt`.
- [x] File tạm trong `DATA_DIR/exports/<id>/` với tên ngẫu nhiên, ghi qua `.tmp`, dọn theo `RETENTION_DAYS` khi có lượt xuất mới. Tên tải về có dấu, `filename*=UTF-8''`, bỏ ký tự cấm.

### Kết quả kiểm thử

- Test xuất (`pytest -k export`): 52 test, đạt hết. Coverage gói export: `xlsx.py` 100%, `dxf.py` 97%, `pdf.py` 97%, `routers/export.py` 97%, `storage.py` 93%, `model.py` 90%.
- Test chia theo file: `test_export_xlsx.py` (12, gồm kiểm công thức bằng `tests/xlsx_formula_eval.py`), `test_export_dxf.py` (14), `test_export_pdf.py` (12), `test_export_api.py` (14).
- Kiểm đầu-cuối trên backend uvicorn thật (cấu hình tạm, admin ngẫu nhiên): hai mẫu `nha-o-1-tang` và `showroom-2-tang`, qua analyze (mock) -> lưu plan -> proposal -> lưu design -> cabling -> export. Số liệu: nhà 1 tầng 7 camera, 5 AP, 12 tuyến, 192,8 m, dài nhất 22,2 m. Showroom 17 camera, 10 AP, 27 tuyến, 526,3 m, dài nhất 28,6 m. Tổng cáp và tuyến dài nhất khớp giữa API cabling và file Excel. DXF đọc lại: audit sạch, INSUNITS=4, số thực thể mỗi layer khớp dữ liệu. PDF nhà 1 tầng 2 trang, showroom 4 trang.

### Chưa kiểm chứng

- Chưa mở DXF bằng AutoCAD (chỉ đọc lại bằng ezdxf). Chưa biết AutoCAD có chấp nhận tên layer có dấu cách `ELV-CAP CAMERA`.
- Chưa mở Excel hoặc LibreOffice. Công thức kiểm bằng bộ đánh giá nhỏ trong test, không phải Excel thật. File không có giá trị tính sẵn nên trình xem không tính công thức sẽ hiện ô trống.
- Chưa đối chiếu nét vẽ PDF và DXF với bản vẽ thật. Vùng phủ AP và vùng nhìn ngoài nhà rất lớn vì bán kính trong rules và thuật toán bố trí chưa đo thực tế (ASSUMPTIONS mục 11).
- Dọn file tạm chạy khi có lượt xuất mới. `services/maintenance.py` chưa gọi dọn `exports/` (ngoài phạm vi đợt này).
- Hiệu năng: xuất showroom 2 tầng khoảng 1 giây cho mỗi định dạng (trên máy Windows phát triển). Chưa đo trên mặt bằng lớn.

## Giai đoạn F: hoàn thiện và triển khai (còn lại)

- [ ] Hoàn thiện Docker và Caddy, kiểm chứng trên máy có Docker (xem DEPLOY.md).
- [ ] Kiểm thử bảo mật và hiệu năng, bổ sung test end-to-end.
- [ ] Sao lưu CSDL và thư mục dữ liệu, quy trình khôi phục.

## Ghi chú cho các giai đoạn sau

- `DATA.md` đã cập nhật: có migration `0001` và `0002`.
- Model `db_models.md` đã lệch ở 3 điểm (username, full_name, building_type và form_inputs_json, login_attempts theo username). Chi tiết trong ASSUMPTIONS.md mục 3.
- Các thay đổi triển khai và bảo mật của đợt này được ghi trong ASSUMPTIONS.md mục 2 và mục 6, và hướng dẫn trong DEPLOY.md.

## Đợt tích hợp: backend thật và giao diện bước 1-2

Chi tiết quyết định: ASSUMPTIONS.md mục 9.

### Xong

- [x] Bản vẽ mẫu (`sample-nha-o-1-tang`, `sample-showroom-2-tang`) phân tích không cần tải lên, danh sách trắng, trả plan từ `samples/`, nguồn `mock`.
- [x] Xem trước PNG cho mẫu qua `GET /files/{file_id}/preview`, tỉ lệ 40 mm/px khớp nền trên giao diện.
- [x] Migration `0003_analysis_json`: cột `projects.analysis_json`. Analyze thành công ghi `analysis`. `GET /api/projects/{id}` trả khóa `analysis`.
- [x] `PUT /api/projects/{id}` nhận `analysis.confirmed_ids` và `analysis.mm_per_px`. Không tạo phiên bản mới. Giao diện có nút xác nhận cảnh báo.
- [x] Giao diện bỏ localStorage (xóa `lib/analysisStore.ts`). Kiểu đồng bộ trong `src/api/types.ts`. Máy chủ giả lập theo cùng hợp đồng.
- [x] Docker: `.dockerignore` và Dockerfile đưa `samples/*.plan.json` vào image. Test văn bản trong `test_deploy_config.py`.
- [x] Tích hợp thật: backend uvicorn (ENV=development, DATA_DIR tạm, SECRET_KEY ngẫu nhiên, admin tạo bằng ELV_ADMIN_PASSWORD ngẫu nhiên), giao diện build do backend phục vụ, trình duyệt headless (chrome-devtools).

### Kết quả kiểm tra tích hợp (thật, trên trình duyệt)

- Đăng nhập, tạo dự án mới, bước 1, dùng "Nhà ở 1 tầng (mẫu)" -> bước 2: hiển thị mặt bằng, nền mờ (opacity 0,4), tỉ lệ 1 px ≈ 40 mm, nhãn "Dữ liệu mô phỏng", cảnh báo vàng.
- Xác nhận một cảnh báo, sửa độ dày tường W-10 (75 -> 100 mm), đổi tên phòng. Tải lại trang: tên phòng, độ dày và trạng thái xác nhận còn nguyên. localStorage trống.
- Tải lên `samples/nha-o-1-tang.dxf` thật -> analyze -> nguồn "Đọc từ DXF", 8 phòng, ảnh nền từ preview. Diện tích phòng lệch dưới 2,6% so với mẫu.
- Tệp `.txt` đổi đuôi `.dxf` -> bị từ chối: "Nội dung file không khớp với đuôi .dxf. File có thể bị đổi tên hoặc hỏng."
- DWG (tiêu đề AC1032 giả) khi thiếu công cụ -> 422 tiếng Việt, kèm hướng dẫn cài ODA File Converter hoặc LibreDWG và cách xuất DXF từ AutoCAD.
- Viewport 390px (emulate, cảm ứng) và 1280px: bước 1 và bước 2 không tràn ngang. Không có lỗi hay cảnh báo console.
- API: mẫu showroom trả 2 tầng, preview 200 image/png. Mã lạ (`../../etc/passwd`) trả 404.
- Lỗi đã sửa trong đợt này: mẫu trả `mm_per_px: null` nên không có nền mờ (đã đặt 40 mm/px cố định). Hợp đồng `mock` boolean và file_id mẫu 32 ký tự (đã sửa phía backend).

### Kiểm thử

- `pytest` (có coverage): **364 passed**, coverage tổng **94%** (trước đợt: 328 test, 94%). Test mới: `test_analysis_store.py` (31 test) và 4 test trong `test_deploy_config.py`.
- `npx tsc --noEmit`: đạt. `npm run build`: đạt.

### Chưa kiểm chứng

- Chưa build hoặc chạy image Docker (không có Docker trên máy). Chỉ kiểm tra bằng văn bản.
- Chưa thử DWG thật (không có công cụ chuyển đổi). Chỉ kiểm tra nhánh báo thiếu công cụ và tệp giả.
- Ảnh và PDF thật chưa thử trong tích hợp.
- DXF đọc ra 25 đoạn tường cho mẫu có 10 bức tường. Số phòng và diện tích khớp, nhưng số đoạn tường chưa gộp.
- Trình duyệt test: chỉ một trình duyệt (Chrome qua chrome-devtools) và một lượt kiểm tra. Không thử Safari hay Firefox.

## Gia cố sau rà bảo mật và QA giai đoạn B (backend)

Chi tiết quyết định và việc chưa làm: ASSUMPTIONS.md mục 10. Triển khai và biến môi trường mới: DEPLOY.md mục 7.

### Xong

- Diện tích phòng DXF chuyển sang thông thủy. Cạnh vuông góc được đưa về mép trong tường đỡ. Mẫu giữ tâm tường (có ghi chú), test suy ra thông thủy của mẫu.
- Tải lên chạy ngoài event loop. Ghi nguyên tử, dọn sạch khi lỗi bất kỳ. File meta ghi cuối cùng.
- AI: hạn mức theo số ô thực gửi (trừ trước, hoàn khi lỗi upstream), deadline cả request, retry 1 lần, timeout 60 giây, giới hạn đồng thời mỗi người (1) và toàn máy chủ (`AI_MAX_CONCURRENT`). Cột `ai_usage.units` (migration 0004).
- Ảnh giải mã và cắt ô trong worker (`image-tiles`).
- Tiến trình con: môi trường tối thiểu, thư mục tạm, RLIMIT_AS (Linux) hoặc Job Object (Windows, ctypes), số tiến trình, đồng thời (`WORKER_MAX_CONCURRENT`), diệt cả cây tiến trình (Job Object, taskkill /T, killpg).
- Chuyển DWG: tắt mặc định ở production (`DWG_CONVERSION_ENABLED`), môi trường tối thiểu, giới hạn bộ nhớ và thời gian, ghi qua tệp tạm.
- Trình đọc DXF: ngân sách (nét, đỉnh, ô lưới, thời gian), lưới không gian cho tường và cửa, đếm thực thể bằng iterator dừng sớm, giới hạn 20 MB, chữ ký DXF bắt buộc, giới hạn đầu ra theo schema.
- Schema: maxItems và maxLength; giới hạn khớp `app/analysis/limits.py` (test kiểm tra).
- `plan_check`: chỉ mục không gian cho tường, cảnh báo tối đa 200.
- Kẹp độ tin cậy AI 0,9; mọi phòng AI cần xác nhận; phòng AI không mang loại ngoài trời; làm sạch tên (ký tự điều khiển, bidi).
- Body: độ sâu JSON cho mọi body không phải multipart. RecursionError được bắt. Giới hạn value_mm và tỉ lệ mm/px.
- Xem trước: Cache-Control dùng setdefault. Kiểm tra số trang PDF cả khi mô phỏng. Scale xem trước PDF theo kích thước trang.
- `analyze` không tự lưu mặt bằng (ghi trong DATA.md mục 10 và trong docstring router).

### Chưa làm

- Cách ly mạng cho tiến trình con (cần container worker riêng hoặc quyết định triển khai).
- Hạ quyền thật trên Windows (restricted token, AppContainer). Linux chỉ hạ quyền khi chạy bằng root.
- Chạy kiểm thử nhánh POSIX (máy phát triển là Windows, không có Docker).
- Thử DWG thật, đo thời gian trên bản vẽ lớn thật.
- Cạnh xiên phòng DXF giữ theo lưới 50 mm.

### Kết quả kiểm thử

- Trước đợt: 364 test, coverage 94% (3046 câu lệnh, 178 chưa chạy).
- Sau đợt: `python -m pytest` trong `backend/`: 434 passed, 0 failed, thời gian 392 giây. Coverage 93% (3585 câu lệnh, 244 chưa chạy).
- Chỗ coverage thấp: `app/analysis/procs.py` 72% (nhánh POSIX và nhánh lỗi Job Object không chạy được trên Windows), `dxf_reader.py` 90%.
- Test mới: `test_dxf_thong_thuy.py`, `test_procs.py`, `test_ai_budget.py`, `test_upload_hardening.py`, `test_input_hardening.py`, `test_worker_extra.py`. Test cũ đã cập nhật: `test_dxf_reader.py`, `test_worker_converters.py`.


## Giai đoạn D: đi cáp, đóng thùng, TIA-568, vật tư (backend)

### Xong

- Đồ thị trục trên trần theo lưới Hanan, mỗi tầng một đồ thị, nối bằng trục đứng và cầu thang, Dijkstra từ rack, hình sao (`cabling/graph.py`).
- Polyline vuông góc, làn 150 mm trên đoạn dùng chung, đếm giao cắt tuyến-tuyến và đè nhãn tên phòng (`cabling/routes.py`).
- Công thức chiều dài: ngang, lên/xuống (có chênh cao tầng), dự phòng 3 m + 0,5 m, hao hụt 10% trên tổng, làm tròn lên 0,1 m (`cabling/lengths.py`).
- TIA-568: đỏ trên 90 m, vàng từ 80 m, trên tổng có hao hụt. Ống D16/D20/D25 và máng theo đoạn trục, lấp đầy 40% và 50%. Kiểm tra cáp điện 200 mm ở dạng hàm, mặt bằng chưa có dữ liệu nên ghi "chưa kiểm tra được, cần hiện trường" (`cabling/tia.py`).
- Đóng thùng 305 m, first-fit giảm dần, không nối cáp, tuyến quá dài báo lỗi (`cabling/bins.py`).
- Vật tư: NVR, ổ cứng (TB và TiB), PoE, switch, tủ rack (U), RJ45, dây nhảy, ống PVC, kẹp, hộp nối, ruột gà ngoài trời, máng khi cần (`cabling/bom.py`).
- API: `POST /api/projects/{id}/cabling` (tính, không ghi, sửa tay qua `overrides`, giữ sửa tay đã lưu). Lưu bằng `PUT` design. Schema `design.schema.json` mở rộng cho `cable_runs`, `bins`, `bom`. Hợp đồng ở DATA.md mục 12 (`routers/cabling.py`, `cabling/service.py`).
- Khóa mới trong `rules.json` (có source và assumed), kiểm tra bằng `test_design_rules.py` vẫn đạt.

### Kết quả kiểm thử

- `pytest -k cabling`: 76 test, tất cả đạt. Gói `app/cabling` và router: coverage 96% (871 câu lệnh, 37 chưa chạy). Chỗ chưa chạy chủ yếu ở nhánh lỗi và nhánh hiếm của service (sửa tay không hợp lệ, máng hết chỗ, thùng quá dài).
- Test vượt 90 m: hành lang 196 m tạo tuyến đỏ `vuot_90m` và `tia.ok = false` (`test_tuyen_dai_hon_90_m_bao_do_va_bao_tia`).
- Mẫu nhà ở 1 tầng: 12 tuyến, tổng 189,8 m, tuyến dài nhất 22,1 m, không tuyến nào vượt 90 m, schema hợp lệ. Mẫu showroom 2 tầng: 27 tuyến, tổng 568,1 m, dài nhất 31,6 m, schema hợp lệ.

### Chưa kiểm chứng và điểm yếu còn lại

- Giảm giao cắt tuyến-tuyến (đếm bằng `count_crossings`, chuẩn trước: nhà ở 44, showroom 193): nay nhà ở 8 (giảm 82%), showroom 50 (giảm 74%), đạt mục tiêu giảm ít nhất 70% trên cả hai. Làn xếp theo thứ tự DFS của cây từ rack (khóa là chuỗi mã rẽ), co khoảng cách làn ở đoạn ngắn, đoạn đứng xếp như đi thẳng, lề 150 mm quanh nhãn khi định tuyến. Tổng cáp nhà ở 189,8 → 192,8 m (+1,6%), showroom 568,1 → 526,3 m. Đè nhãn không tăng (nhà ở 5 → 3 lần, showroom 3 → 3). Giao cắt còn lại CHƯA chứng minh là bất khả tránh, chủ yếu gần rack. Chưa làm: nhiều cổng vào rack, tie-break Dijkstra theo giao cắt. Test: `test_cabling_crossings.py` và ca tay trong `test_cabling_routes.py`. Giả định mới ghi ở ASSUMPTIONS.md mục 12.
- Đường kính ống (lòng trong), máng, cáp, công suất PoE, dung lượng ổ, hao hụt thi công, cao rack mặc định 1800 mm đều là giả định trong rules, chưa đối chiếu catalogue.
- Cách đọc `cable.vertical_slack_mm` (dự phòng hay khoảng trần-thiết bị) cần chốt. Bộ tính dùng khóa mới `device_drop_mm` theo brief.
- Cáp điện: mặt bằng không có dữ liệu cáp điện nên chưa kiểm tra được khoảng cách 200 mm. Hàm kiểm tra đã có, cần dữ liệu đầu vào.
- Cáp đi trong bề dày tường và dọc đường tâm tường bị coi như không cắt. Xuyên tường chỗ khác cửa bị phạt (khoan lỗ), cần xác nhận hiện trường.
- Hộp mã thiết bị chưa được tính là vật cản khi đè nhãn. Chỉ tên phòng.
- Điều khoản TCVN chưa xác minh. Tham chiếu TIA-568/569 là khung tính toán, không phải kết luận pháp lý.
- Thời gian tính: nhà ở khoảng 1 giây, showroom khoảng 2 giây mỗi lần POST (đo trên máy phát triển, Windows).

## Giao diện bước 3-4 (frontend)

- Bước 3 (duyệt camera và wifi) đã có đủ: bảng có lọc và sắp xếp, thẻ trên điện thoại, mặt bằng SVG, vùng nhìn nét đứt, vùng phủ AP, bật tắt lớp, kéo, xoay, đổi loại, thêm, xóa, khóa, hoàn tác và làm lại, lỗi cứng đỏ, Áp dụng khóa khi còn lỗi, đề xuất lại có xác nhận.
- Bước 4 (tuyến dây) làm mới: nối `POST /api/projects/{id}/cabling`, mặt bằng tuyến (camera đỏ nét liền, wifi xanh nét đứt, chọn tầng, bật tắt lớp, chạm chọn tuyến), bảng tuyến có sửa số đo tay (tính lại tổng, thùng, vật tư), huy hiệu đỏ trên 90 m và vàng từ 80 m, số liệu chính, thùng 305 m, TIA-568, vật tư, "Xác nhận tuyến" lưu bằng PUT design. Tuyến vượt 90 m khóa nút xác nhận.
- Kiểm thử: `npm run test:wizard` (11 test hàm thuần), trình duyệt thật 33/33 đạt trên nhà ở mẫu và showroom, 390 px và 1280 px. Chưa làm: xóa sửa tay đã lưu về tự tính (API không nhận giá trị rỗng), "cần đề xuất lại" còn dựa vào localStorage theo trình duyệt, lớp đi làn vẫn do backend tính.

## Bước 5 tải xuống (frontend)

- Bước 5 (`wizard/steps/ExportStep.tsx`) thay placeholder: tóm tắt số liệu từ `POST cabling` (không ghi gì), cảnh báo đỏ khi còn tuyến vượt 90 m, số giá trị giả định, ba thẻ DXF, Excel, PDF với trạng thái đang tạo, thành công, lỗi tiếng Việt kèm nút về đúng bước (409 thiếu mặt bằng, thiết bị, rack, tuyến), "Tải tất cả" tuần tự 3 file, nút về bước 4. Tên file lấy từ `filename*` UTF-8. Tải qua `requestBlob` (POST có CSRF), `lib/exportFiles.ts` là hàm thuần.
- Kiểm thử: `npm run test:export` (11 test). Trình duyệt thật (playwright-core, backend uvicorn tạm): wizard 5 bước cho nhà ở và showroom, tải 3 file bằng nút từng thẻ (nhà ở) và bằng "Tải tất cả" (showroom). DXF có đủ 6 layer ELV, INSUNITS=4. Excel có 3 sheet và công thức. PDF trích được "Phòng ngủ", "Hành lang". 390 px cảm ứng không tràn ngang, nút đều từ 44 px. Dự án trống hiện đúng lỗi và nút "Về bước 1".
- Chưa làm: mở DXF và Excel bằng AutoCAD và Excel thật, kiểm tra giảm chuyển động bằng trình duyệt (chỉ thêm `motion-safe:`), tải lại trang giữa lúc đang tạo file.
