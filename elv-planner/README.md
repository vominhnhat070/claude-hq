# ELV Planner

ELV Planner là ứng dụng nội bộ giúp kỹ sư lập phương án hệ thống ELV cho công trình: camera giám sát, wifi và tuyến cáp. Ứng dụng đọc bản vẽ mặt bằng (DXF, PDF, ảnh), cho kỹ sư kiểm tra và sửa mặt bằng, rồi (khi hoàn thiện) đề xuất vị trí thiết bị và tuyến dây. Dữ liệu nằm trên máy chủ nội bộ, chỉ người có tài khoản mới vào được.

**Trạng thái:** phiên bản 0.1.0, đang phát triển. Backend đã có các nhóm chức năng chính. Giao diện đã làm xong bước 1 và bước 2. Bước 3 đến bước 5, xuất file và đi dây chưa có. Chi tiết ở mục "Tính năng".

## Tính năng

### Đã có

- **Tài khoản nội bộ.** Quản trị viên tạo tài khoản, khóa, mở khóa, đổi vai trò, đặt lại mật khẩu. Đăng nhập sai nhiều lần sẽ bị khóa tạm.
- **Quản lý dự án.** Tạo, tìm, mở, nhân bản và xóa dự án (xóa mềm, xóa luôn file tải lên).
- **Tải bản vẽ.** Nhận DXF, PDF, JPG, JPEG, PNG, tối đa 25 MB mỗi tệp. DWG chỉ đọc được khi máy chủ có công cụ chuyển đổi và được bật. Mặc định DWG tắt ở môi trường production.
- **Đọc bản vẽ tự động.** Từ DXF: tường, phòng (theo nhãn tiếng Việt), cửa, kích thước, cầu thang, tầng. DXF không tốn lượt AI.
- **Nhận diện bằng AI.** Ảnh và PDF được Claude đọc khi máy chủ có khóa API. Mặc định mỗi người dùng 50 lượt mỗi ngày.
- **Chế độ mô phỏng.** Hai bản vẽ mẫu (nhà ở 1 tầng, showroom 2 tầng) để thử giao diện mà không cần khóa AI. Kết quả được đánh dấu "Dữ liệu mô phỏng".
- **Kiểm tra mặt bằng (bước 2).** Vẽ thêm tường, sửa phòng, tường, cửa và kích thước. Hiệu chỉnh tỉ lệ bằng một số đo đã biết. Hoàn tác, làm lại. Lưu tự động. Danh sách cảnh báo cần xác nhận.
- **Kiểm tra mặt bằng trên máy chủ.** Kiểm tra cấu trúc và các lỗi logic cơ bản: tường chưa khép phòng, cửa lệch tường, diện tích lệch.
- **Quy tắc đề xuất camera, wifi, rack.** Máy chủ có API đề xuất theo quy tắc, dựa trên `backend/app/config/rules.json`. Giao diện chưa dùng API này.
- **Ràng buộc cứng khi lưu thiết kế.** Camera không đặt trong phòng ngủ, WC, phòng thay đồ. Không đặt trên hoặc trong tường. Phải nằm trong mặt bằng. Máy chủ trả lỗi 422 nếu vi phạm.
- **Phiên bản.** Mỗi lần mặt bằng hoặc thiết kế thay đổi, máy chủ tạo một phiên bản mới. Mỗi dự án giữ tối đa 50 phiên bản. API khôi phục phiên bản có sẵn. Giao diện chưa có màn hình cho việc này.

### Đang phát triển hoặc chưa có

- **Bước 3 "Duyệt camera và wifi", bước 4 "Tuyến dây", bước 5 "Tải xuống".** Giao diện hiện hiển thị "Sẽ có ở giai đoạn sau".
- **Đi dây.** Tuyến cáp hình sao, kiểm tra 90 m trên đường đi thực, tách cáp điện 200 mm, phân bổ thùng cáp 305 m. Chưa làm.
- **NVR và ổ cứng.** Tính số kênh và dung lượng theo số ngày lưu. Chưa làm.
- **Xuất file.** DXF, Excel, PDF: chưa có. Thư mục `exports` đã được dành sẵn.
- **Đăng nhập SSO hoặc LDAP.** Chưa làm. Lớp `AuthProvider` đã sẵn để thêm sau.
- **Màn hình phiên bản trên giao diện.** Chưa có. API đã có.
- **Sao lưu và khôi phục.** Script `scripts/backup.sh`, `scripts/restore.sh` và bản PowerShell đang được viết. Xem `docs/SAO-LUU-KHOI-PHUC.md`.

## Kiến trúc

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic. Migration chạy tự động khi ứng dụng khởi động. Mặc định dùng SQLite. Đặt `DATABASE_URL` để dùng PostgreSQL.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS. Build ra `frontend/dist`. Backend phục vụ luôn thư mục này.
- **Xử lý file không tin cậy.** DXF, PDF, ảnh và DWG được đọc trong tiến trình con riêng (`python -I`), có giới hạn thời gian và bộ nhớ.
- **Triển khai.** Docker Compose gồm hai container: `app` (backend và giao diện) và `caddy` (HTTPS nội bộ bằng `tls internal`). Chỉ Caddy nhận kết nối từ bên ngoài.

```
Trình duyệt --HTTPS--> caddy (cổng 443) --HTTP nội bộ--> app (uvicorn, cổng 8000) --> SQLite, uploads, exports
```

## Chạy thử trên máy phát triển

Cần: Python 3.12, Node.js 22 (LTS). Lệnh dưới đây viết cho Windows PowerShell. Bản Linux ở sau.

**1. Tạo môi trường ảo và cài thư viện.** Chạy trong thư mục `elv-planner`:

```powershell
cd D:\claude\claude-hq\elv-planner
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

**2. Tạo file `.env`.** Sao chép từ mẫu, rồi sửa các dòng sau cho chạy thử trên máy:

```powershell
Copy-Item .env.example .env
```

Mở `.env` và đặt:

```
ENV=development
DOMAIN=localhost
COOKIE_SECURE=false
CORS_ORIGINS=http://localhost:5173,http://localhost:8000
SECRET_KEY=<chuỗi ngẫu nhiên, ít nhất 32 ký tự>
```

Tạo `SECRET_KEY`:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

**3. Build giao diện, tạo tài khoản quản trị, chạy máy chủ.**

```powershell
cd frontend
npm ci
npm run build
cd ..\backend
..\.venv\Scripts\python.exe -m app.create_admin --username admin
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở trình duyệt tại `http://localhost:8000`. Lệnh `create_admin` hỏi mật khẩu (tối thiểu 10 ký tự). Không có mật khẩu mặc định.

**Bản Linux (bash):**

```bash
cd elv-planner
python3.12 -m venv .venv && .venv/bin/python -m pip install -r backend/requirements.txt
cp .env.example .env   # rồi sửa .env như bước 2 ở trên
(cd frontend && npm ci && npm run build)
(cd backend && ../.venv/bin/python -m app.create_admin --username admin && ../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000)
```

Ghi chú: hiện chưa có script chạy một lệnh. Các khối lệnh trên là ngắn nhất đã đối chiếu với mã nguồn.

**Chạy giao diện ở chế độ phát triển (có nóng lại khi sửa mã):** giữ backend chạy ở cổng 8000, rồi mở terminal khác:

```powershell
cd frontend
npm run dev
```

Mở `http://localhost:5173`. Vite chuyển `/api` sang cổng 8000. Cần `CORS_ORIGINS` có `http://localhost:5173` như ở bước 2.

## Chạy test

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest
```

Bộ test tự bật báo cáo độ phủ (cấu hình trong `backend/pytest.ini`). Lần chạy gần nhất ghi trong `PROGRESS.md` có 434 test đạt, mất khoảng 6 đến 7 phút. Test dùng SQLite tạm và tự sinh `SECRET_KEY`. Không cần file `.env`.

Kiểm tra giao diện:

```powershell
cd frontend
npm run typecheck
npm run test:labels
```

Linux: thay `..\.venv\Scripts\python.exe` bằng `../.venv/bin/python`.

## Cấu trúc thư mục

```
elv-planner/
├─ backend/              Mã máy chủ (FastAPI)
│  ├─ app/               routers, auth, analysis (đọc bản vẽ), design (quy tắc camera/wifi/rack),
│  │                     services, schemas (JSON Schema), config/rules.json (quy tắc kỹ thuật)
│  ├─ alembic/           Migration CSDL
│  ├─ tests/             Bộ test pytest
│  └─ requirements.txt   Thư viện, phiên bản đã ghim
├─ frontend/             Giao diện (React + Vite)
│  ├─ src/i18n/vi.ts     Toàn bộ chữ hiển thị tiếng Việt
│  └─ dist/              Sản phẩm build (sinh ra khi npm run build)
├─ deploy/Caddyfile      Cấu hình HTTPS nội bộ
├─ samples/              Bản vẽ mẫu (DXF và mặt bằng mô phỏng .plan.json)
├─ scripts/              Sao lưu và khôi phục (đang viết)
├─ docs/                 Hướng dẫn sử dụng, sao lưu, khắc phục sự cố
├─ Dockerfile, docker-compose.yml, .env.example
├─ DEPLOY.md             Triển khai trên máy chủ
├─ ASSUMPTIONS.md        Giả định và quyết định kỹ thuật
├─ PROGRESS.md           Tiến độ theo giai đoạn
└─ DATA.md               Mô hình dữ liệu, schema, API nhập mặt bằng
```

Khi chạy, thư mục `data/` (CSDL, file tải lên) và `.venv/` được tạo ra. Cả hai đã nằm trong `.gitignore`. Không đưa `.env` lên kho mã.

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [DEPLOY.md](DEPLOY.md) | Cài đặt trên máy chủ bằng Docker, HTTPS nội bộ, kiểm tra, nâng cấp |
| [docs/HUONG-DAN-SU-DUNG.md](docs/HUONG-DAN-SU-DUNG.md) | Hướng dẫn kỹ sư: các bước, giả định, quy tắc, tài khoản, thuật ngữ |
| [docs/SAO-LUU-KHOI-PHUC.md](docs/SAO-LUU-KHOI-PHUC.md) | Sao lưu, khôi phục, lịch chạy |
| [docs/KHAC-PHUC-SU-CO.md](docs/KHAC-PHUC-SU-CO.md) | Bảng triệu chứng, nguyên nhân và cách xử lý |
| [ASSUMPTIONS.md](ASSUMPTIONS.md) | Giả định đang dùng và cần xác nhận |
| [PROGRESS.md](PROGRESS.md) | Tiến độ, việc còn lại, chưa kiểm chứng |
| [DATA.md](DATA.md) | Mô hình dữ liệu, schema, API |

## Giấy phép và phụ thuộc cần lưu ý

- **PyMuPDF không được dùng** vì giấy phép AGPL. PDF được đọc bằng pypdfium2 (Apache-2.0 hoặc BSD) kèm binary PDFium.
- **ezdxf** đọc và ghi DXF thuần Python, không cần phần mềm ngoài.
- **ODA File Converter** (chuyển DWG) là phần mềm của bên thứ ba, có điều khoản sử dụng riêng. Đọc điều khoản trước khi cài trên máy chủ công ty. Ứng dụng không đi kèm công cụ này trong image Docker.
- **LibreDWG** (lệnh `dwg2dxf`) theo giấy phép GPL. Ứng dụng gọi nó như chương trình ngoài. Nếu cần, hỏi bộ phận pháp lý trước khi triển khai.
- **Dữ liệu gửi tới AI.** Khi dùng nhận diện ảnh hoặc PDF, nội dung bản vẽ được gửi tới API của Anthropic (dịch vụ bên ngoài). Cần được công ty đồng ý trước khi dùng với bản vẽ thật.
- Trước khi phát hành ra ngoài công ty, kiểm tra giấy phép của toàn bộ thư viện trong `backend/requirements.txt` và `frontend/package.json`.

## Giới hạn đã biết

- **Chưa chạy thật trên Docker.** Cấu hình Docker, Caddy và healthcheck mới được kiểm tra bằng văn bản và test. Chi tiết trong `DEPLOY.md`, mục "Chưa kiểm thử".
- **Chưa gọi API Claude thật.** Tên model `claude-opus-5-5` mặc định chưa được xác nhận bằng lệnh gọi thật.
- **DWG chưa thử với công cụ thật.** Chỉ kiểm tra nhánh báo thiếu công cụ.
- **Chưa thử DXF do AutoCAD xuất.** Hai mẫu đọc được do script trong `samples/` sinh ra.
- **Giới hạn bộ nhớ tiến trình con trên Windows** chưa có. Chỉ có giới hạn thời gian và số tiến trình.
- **Tiến trình con có mạng.** Container không cách ly mạng cho tiến trình đọc file.
- **Diện tích phòng DXF** là thông thủy, nhưng cạnh xiên giữ theo lưới 50 mm (sai số khoảng 25 mm mỗi cạnh).
- **Khóa đăng nhập theo tài khoản** cho mọi IP. Người khác có thể cố tình sai mật khẩu để khóa tạm một tài khoản.
- **Quy tắc camera, wifi, dây** là giả định cho đến khi đối chiếu với thiết bị và tiêu chuẩn thật. Xem `ASSUMPTIONS.md`.
