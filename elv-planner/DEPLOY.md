# Triển khai ELV Planner trên máy chủ nội bộ

Tài liệu này hướng dẫn cài ELV Planner trên một máy chủ nội bộ bằng Docker. Làm theo đúng thứ tự, từng bước một. Mỗi bước có lệnh để sao chép.

> **Trạng thái kiểm thử.** Cấu hình Docker, Caddy và các quy tắc bảo mật đã được kiểm tra bằng văn bản và bằng bộ test tự động. **Chưa chạy thật trên Docker.** Người viết chưa có máy có Docker để thử. Mục 14 liệt kê những phần chưa kiểm thử. Hãy làm đủ mục 15 (Checklist) trước khi cho nhân viên dùng.

---

## 1. Chuẩn bị máy chủ

Bạn cần:

| Hạng mục | Yêu cầu |
|---|---|
| Hệ điều hành | **Ubuntu Server 22.04 trở lên (khuyến nghị).** Windows Server cũng được nếu có Docker chạy container Linux. Xem mục 2b. |
| CPU | Tối thiểu 2 lõi |
| RAM | Tối thiểu 4 GB. Ứng dụng giới hạn 1 GB, Caddy 256 MB, phần còn lại cho hệ điều hành và Docker. |
| Ổ đĩa | Tối thiểu 20 GB trống. Dung lượng thực tế phụ thuộc số bản vẽ tải lên. |
| Địa chỉ IP | Cố định, ví dụ `10.0.0.5`. |
| Mạng | Cổng 80 và 443 mở trong mạng nội bộ. |
| Internet | Lần đầu cần Internet để tải image Docker. Nếu bật AI, máy chủ cần ra được dịch vụ API của Anthropic (cổng 443). |
| Tài khoản | Một tài khoản có quyền `sudo` (Ubuntu) hoặc quyền Administrator (Windows). |

Đặt tên máy chủ và IP cố định trước khi làm tiếp. Ghi lại IP để dùng ở mục 8.

---

## 2a. Cài Docker trên Ubuntu

Mở terminal trên máy chủ và chạy lần lượt:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
```

Đóng terminal, mở lại (để nhận quyền nhóm `docker`), rồi kiểm tra:

```bash
docker --version
docker compose version
docker run --rm hello-world
```

Kết quả đúng: lệnh thứ ba in ra dòng "Hello from Docker!". Nếu `docker compose version` báo lỗi, cài plugin Compose theo hướng dẫn chính thức của Docker (docs.docker.com).

Ghi chú: `curl ... | sudo sh` là script cài đặt tiện lợi của Docker. Nếu công ty có quy định về cài phần mềm, dùng cách cài từ kho apt chính thức của Docker.

---

## 2b. Cài Docker trên Windows Server (không khuyến nghị)

ELV Planner chạy trong container **Linux**. Vì vậy Windows Server phải có Docker chạy được container Linux. Cách thường dùng là Docker Desktop với WSL2, hoặc Docker Engine trong WSL2. Chế độ mặc định của Docker Engine trên Windows Server là container Windows, không chạy được ứng dụng này.

Cách này **chưa được thử**. Hai điểm cần biết:

- Docker Desktop đổi IP của mọi người dùng thành một IP chung (NAT). Khi đó giới hạn đăng nhập theo IP sẽ dùng chung cho cả nhóm. Xem mục 14.
- Nếu có thể, dùng Ubuntu (mục 2a).

Kiểm tra sau khi cài:

```powershell
docker version
docker compose version
```

Trong Docker Desktop, bật chế độ **Linux containers** (không phải Windows containers).

---

## 3. Lấy mã nguồn

Chọn một trong hai cách.

**Cách A: dùng Git.** Thay địa chỉ kho mã bằng địa chỉ của công ty:

```bash
cd /opt
sudo git clone <địa-chỉ-kho-mã-của-công-ty> elv-planner
cd /opt/elv-planner
```

**Cách B: chép thư mục.** Chép toàn bộ thư mục `elv-planner` (kể cả `frontend/` và `samples/`) lên máy chủ, ví dụ vào `/opt/elv-planner`. Không chép `.venv/`, `data/` hay `frontend/node_modules/` từ máy phát triển.

Từ đây, mọi lệnh trong tài liệu này chạy trong thư mục `elv-planner` (thư mục có file `docker-compose.yml`).

```bash
cd /opt/elv-planner
ls docker-compose.yml Dockerfile .env.example
```

---

## 4. Tạo file `.env`

File `.env` chứa mật khẩu và khóa bí mật. **Không đưa file này lên kho mã. Không gửi qua chat hay email.**

```bash
cp .env.example .env
chmod 600 .env
```

Tạo khóa bí mật (chạy lệnh này, rồi dán kết quả vào `SECRET_KEY`):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Nếu máy chưa có Python, chạy lệnh trên bằng Docker:

```bash
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Mở `.env` bằng trình soạn thảo (ví dụ `nano .env`) và điền các biến sau. Giải thích từng biến nằm trong bảng.

### Các biến bắt buộc

| Biến | Ý nghĩa | Cách điền |
|---|---|---|
| `ENV` | Môi trường chạy. | Để `production`. |
| `DOMAIN` | Tên miền nội bộ người dùng gõ vào trình duyệt, không có `https://`. | Ví dụ `elv.congty.local`. Xem lưu ý bên dưới. |
| `COOKIE_SECURE` | Bật cookie an toàn (chỉ gửi qua HTTPS). | Để `true`. |
| `SECRET_KEY` | Khóa ký cookie đăng nhập. Ít nhất 32 ký tự. | Dán chuỗi tạo ở trên. **Đổi khóa này sẽ đăng xuất mọi người.** |
| `CORS_ORIGINS` | Thêm địa chỉ khác được gọi API, cách nhau bằng dấu phẩy. | Để trống nếu chỉ dùng `DOMAIN`. Chỉ nhận `https://...`. Không dùng `*`. |

**Lưu ý về `DOMAIN`:**

- File `.env.example` hiện ghi mẫu là `planner.cong-ty.local`. Tài liệu này dùng `elv.congty.local` làm ví dụ. Hãy đặt tên thật của bạn.
- Khuyến nghị **không dùng đuôi `.local`** nếu mạng có mDNS (Bonjour, Avahi). Máy có thể phân giải tên `.local` lạ hoặc chậm. Nên dùng tên thuộc miền công ty có DNS nội bộ, ví dụ `elv.congty.vn`, hoặc nhờ bộ phận IT cấp tên.
- Đổi `DOMAIN` sau khi đã chạy thì phải chạy lại `docker compose up -d` và làm lại mục 9 (chứng chỉ, DNS).

### Các biến về AI (nhận diện ảnh và PDF)

| Biến | Ý nghĩa | Cách điền |
|---|---|---|
| `CLAUDE_API_KEY` | Khóa API của Anthropic. | Để trống nếu chưa dùng AI. Khi trống, ảnh và PDF sẽ ra "Dữ liệu mô phỏng". Không ghi khóa vào file mẫu hay vào mã nguồn. |
| `CLAUDE_VISION_MODEL` | Tên model nhận diện bản vẽ. | Mặc định `claude-opus-5-5`. Nếu báo model không hợp lệ, thử `claude-sonnet-5-5`. Tên này chưa được gọi thật để xác nhận. |
| `ELV_MOCK_AI` | Luôn dùng dữ liệu mô phỏng cho ảnh và PDF. | Để `0`. Đặt `1` chỉ khi muốn tạm tắt AI. |
| `AI_CALLS_PER_USER_PER_DAY` | Số lượt AI mỗi người mỗi ngày. Đếm theo UTC. | Mặc định `50`. Mỗi ô ảnh gửi đi tốn một lượt. |
| `AI_MAX_CONCURRENT` | Số phân tích AI chạy cùng lúc trên cả máy chủ. Vượt thì báo 429. | Mặc định `4`. |
| `AI_REQUEST_DEADLINE_S` | Thời hạn (giây) cho cả một lần phân tích AI. | Mặc định `180`. |

### Các biến về dữ liệu và lưu trữ

| Biến | Ý nghĩa | Cách điền |
|---|---|---|
| `DATABASE_URL` | Đường dẫn CSDL. | **Trong Docker, `docker-compose.yml` đặt sẵn SQLite, nên giá trị trong `.env` bị bỏ qua.** Để trống. Muốn dùng PostgreSQL phải sửa `docker-compose.yml`. |
| `DATA_DIR` | Thư mục dữ liệu. | **Trong Docker, bị bỏ qua** (đặt là `/data`). |
| `UPLOAD_MAX_MB` | Dung lượng tối đa một tệp tải lên (MB). | Mặc định `25`. Caddy cũng giới hạn 30 MB ở tầng proxy. Muốn tăng quá 25 MB, phải sửa cả `deploy/Caddyfile` (`request_body`). |
| `DXF_MAX_MB` | Dung lượng tối đa một file DXF (MB). | Mặc định `20`. |
| `API_JSON_MAX_KB` | Dung lượng tối đa body JSON của API (KB). | Mặc định `2048`. |
| `MAX_VERSIONS_PER_PROJECT` | Số phiên bản giữ lại mỗi dự án. | Mặc định `50`. Bản cũ nhất bị xóa khi vượt. |
| `RETENTION_DAYS` | Số ngày giữ file tải lên. Quá hạn sẽ tự xóa (chạy mỗi giờ). | Mặc định `90`. |

### Các biến về đăng nhập

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `SESSION_HOURS` | Thời gian sống của phiên đăng nhập (giờ, tối đa 168). | `12` |
| `LOGIN_MAX_FAILURES` | Số lần sai theo cặp (tài khoản, IP) trước khi khóa tạm. | `5` |
| `LOGIN_WINDOW_MINUTES` | Cửa sổ thời gian của khóa theo cặp (phút). | `15` |
| `ACCOUNT_LOCK_MAX_FAILURES` | Số lần sai theo tài khoản (mọi IP) trước khi khóa tạm. | `20` |
| `ACCOUNT_LOCK_WINDOW_MINUTES` | Cửa sổ thời gian của khóa theo tài khoản (phút). | `60` |
| `RATE_LIMIT_ENABLED` | Bật giới hạn tốc độ. | `true`. Chỉ tắt khi kiểm thử. |
| `RATE_LIMIT_DEFAULT` | Giới hạn chung cho mỗi IP. | `120/minute` |
| `RATE_LIMIT_LOGIN` | Giới hạn đăng nhập cho mỗi IP. | `10/minute` |
| `AUTH_PROVIDER` | Nhà cung cấp đăng nhập. | `local`. Hiện chỉ có tài khoản nội bộ. |

### Các biến về xử lý file (DWG và tiến trình con)

| Biến | Ý nghĩa | Cách điền |
|---|---|---|
| `DWG_CONVERSION_ENABLED` | Bật đọc file DWG. | Để trống (DWG tắt ở production). Đặt `true` chỉ khi đã có công cụ chuyển đổi. Image Docker hiện **không có** công cụ này. |
| `ODA_CONVERTER_PATH` | Đường dẫn ODA File Converter. | Để trống. |
| `WORKER_MEMORY_MB`, `CONVERTER_MEMORY_MB` | Giới hạn bộ nhớ cho tiến trình xử lý file và chuyển DWG (MB). | `768`. Phải thấp hơn giới hạn 1 GB của container `app`. |
| `WORKER_MAX_CONCURRENT` | Số tiến trình xử lý file chạy cùng lúc. Vượt thì báo 429. | `2` |
| `WORKER_TIMEOUT_S` | Thời gian tối đa cho một tiến trình xử lý file (giây). | `60` |
| `DXF_MAX_ENTITIES` | Số thực thể tối đa trong một DXF. | `200000` |
| `IMAGE_MAX_PIXELS` | Số điểm ảnh tối đa của một ảnh. | `40000000` |

Sau khi sửa `.env`, kiểm tra lại: không còn dòng nào để trống mà bạn cần, `SECRET_KEY` dài ít nhất 32 ký tự, `DOMAIN` đúng tên sẽ gõ trên trình duyệt.

---

## 5. Ghim phiên bản image (nên làm trước khi đưa vào dùng)

Các tag như `caddy:2`, `python:3.12-slim`, `node:22-slim` có thể đổi nội dung khi nhà phát hành cập nhật. Ghim digest để lần triển khai nào cũng dùng đúng một bản image.

```bash
docker buildx imagetools inspect caddy:2
docker buildx imagetools inspect python:3.12-slim
docker buildx imagetools inspect node:22-slim
```

Trong mỗi kết quả, tìm dòng `Digest: sha256:...`. Sửa `docker-compose.yml` và `Dockerfile` theo mẫu:

```
image: caddy:2.X.Y@sha256:<digest>
FROM python:3.12-slim@sha256:<digest> AS runtime
```

Ghi lại ngày ghim và phiên bản vào sổ vận hành. Khi cập nhật, làm lại bước này.

---

## 6. Chạy ứng dụng

Từ thư mục `elv-planner`:

```bash
docker compose up -d --build
```

Lần đầu mất vài phút: Docker build giao diện bằng Node, cài thư viện Python, rồi đóng gói image. Lệnh này có thể báo lỗi nếu `.env` thiếu `DOMAIN` hoặc `SECRET_KEY`. Xem mục 13.

Kiểm tra trạng thái:

```bash
docker compose ps
```

Chờ đến khi cột `STATUS` của cả hai dịch vụ `app` và `caddy` hiện **`healthy`** (có thể mất khoảng một phút). Nếu chưa, xem log (mục 11).

---

## 7. Tạo tài khoản quản trị đầu tiên

Ứng dụng không có mật khẩu mặc định. Bạn phải tạo quản trị viên đầu tiên:

```bash
docker compose exec -it app python -m app.create_admin --username admin
```

Lệnh hỏi mật khẩu hai lần (không hiển thị khi gõ). Mật khẩu tối thiểu 10 ký tự. Thông báo thành công: "Đã tạo tài khoản quản trị 'admin'."

Khuyến nghị:

- Tạo **ít nhất hai** quản trị viên (ví dụ `admin` và `admin2`). Nếu chỉ có một, khi quên mật khẩu sẽ rất khó lấy lại. Xem `docs/KHAC-PHUC-SU-CO.md`.
- Dùng tên đăng nhập không dấu, ví dụ `quan.tri.1`.
- Không dùng chung một tài khoản cho nhiều người.

Tên đăng nhập chỉ gồm chữ không dấu, số, dấu chấm, gạch dưới, gạch ngang, từ 3 đến 64 ký tự.

---

## 8. Trỏ tên miền nội bộ về máy chủ

Các máy người dùng phải phân giải được `DOMAIN` về IP của máy chủ.

**Cách A (khuyến nghị): nhờ bộ phận IT thêm bản ghi A trên DNS nội bộ.** Ví dụ `elv.congty.local` → `10.0.0.5`.

**Cách B (tạm thời, cho từng máy): sửa file hosts.**

- Windows: mở Notepad bằng quyền Administrator, mở file `C:\Windows\System32\drivers\etc\hosts`, thêm dòng:

  ```
  10.0.0.5    elv.congty.local
  ```

- macOS hoặc Linux: `sudo nano /etc/hosts`, thêm cùng dòng.

Kiểm tra từ máy người dùng:

```bash
ping elv.congty.local
```

Phải ra đúng IP máy chủ. Thay `elv.congty.local` bằng `DOMAIN` của bạn.

---

## 9. HTTPS nội bộ (chứng chỉ của Caddy)

Caddy được cấu hình `tls internal`: tự tạo một CA (tổ chức cấp chứng chỉ) nội bộ và cấp chứng chỉ cho `DOMAIN`. Trình duyệt sẽ báo "không an toàn" cho đến khi máy người dùng **tin CA này**.

### 9.1. Lấy file gốc của CA

Chạy trên máy chủ, trong thư mục `elv-planner`:

```bash
docker compose exec caddy ls /data/caddy/pki/authorities/local/
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./root.crt
```

Nếu lệnh `ls` không thấy `root.crt`, Caddy chưa khởi động xong. Đợi thêm một phút rồi thử lại (mục 11 nếu vẫn không có).

Chép file `root.crt` về máy quản trị, rồi cài cho từng loại máy ở mục 9.2. **Chỉ phát file này cho người dùng qua kênh nội bộ.** File này là gốc tin cậy của hệ thống.

### 9.2. Cài `root.crt` cho từng hệ điều hành

**Windows:**

1. Nhấp đúp `root.crt`.
2. Chọn **Install Certificate**.
3. Chọn **Local Machine**, bấm Next (cần quyền Administrator).
4. Chọn **Place all certificates in the following store**, bấm **Browse**, chọn **Trusted Root Certification Authorities**.
5. Bấm Next, Finish. Xác nhận cảnh báo bảo mật.

**macOS:**

1. Mở **Keychain Access** (Truy cập Keychain).
2. Kéo `root.crt` vào mục **System**.
3. Nhấp đúp chứng chỉ vừa thêm, mở **Trust**, chọn **Always Trust**. Nhập mật khẩu quản trị.

**Ubuntu hoặc Debian:**

```bash
sudo cp root.crt /usr/local/share/ca-certificates/elv-planner-root.crt
sudo update-ca-certificates
```

**Firefox (mọi hệ điều hành):** Firefox dùng kho chứng chỉ riêng.

1. Mở **Settings** (Cài đặt), tìm "certificates".
2. Bấm **View Certificates**, tab **Authorities**, bấm **Import**.
3. Chọn `root.crt`, tick **Trust this CA to identify websites**, OK.

Sau khi cài, đóng hết trình duyệt, mở lại, rồi vào `https://<DOMAIN>`. Ổ khóa phải hiện trạng thái bảo mật, không còn cảnh báo.

### 9.3. Khi chưa cài được chứng chỉ

Nếu công ty có chứng chỉ riêng (wildcard hoặc của CA doanh nghiệp), dùng chứng chỉ đó thay cho `tls internal`. Đây là thay đổi trong `deploy/Caddyfile`. Chưa có hướng dẫn riêng cho việc này. Hỏi người phụ trách mã nguồn.

---

## 10. Kiểm tra sức khỏe và kiểm chứng

Mỗi bước dưới đây có kết quả mong đợi. Nếu không khớp, xem mục 13 hoặc `docs/KHAC-PHUC-SU-CO.md`.

**10.1. Kiểm tra trạng thái container:**

```bash
docker compose ps
```

Kết quả mong đợi: `app` và `caddy` đều `healthy`.

**10.2. Kiểm tra API sức khỏe qua HTTPS:**

```bash
curl -s https://elv.congty.local/api/health
```

Thay `elv.congty.local` bằng `DOMAIN`. Nếu chưa cài `root.crt` trên máy này, thêm `-k` tạm để bỏ qua kiểm tra chứng chỉ:

```bash
curl -sk https://elv.congty.local/api/health
```

Kết quả mong đợi (JSON): `{"status":"ok","db":"ok","version":"0.1.0"}`. Nếu trả `"status":"degraded"` và mã 503, CSDL có lỗi.

**10.3. Kiểm tra từ bên trong container:**

```bash
docker compose exec app python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/health').read())"
```

Kết quả mong đợi: chuỗi có `"status": "ok"`.

**10.4. Kiểm tra giới hạn đăng nhập sau proxy.** Mục đích: xác nhận máy chủ đếm đúng IP người dùng, không bị giả mạo qua header `X-Forwarded-For`.

Chạy từ một máy Linux hoặc Git Bash (cần `curl`). Trước khi chạy, đợi ít nhất một phút sau lần đăng nhập gần nhất để bộ đếm được reset. Thay `elv.congty.local` bằng `DOMAIN`:

```bash
export DOMAIN=elv.congty.local
for i in $(seq 1 20); do
  curl -sk -o /dev/null -w "%{http_code} " \
    -H "Origin: https://$DOMAIN" \
    -H "Content-Type: application/json" \
    -H "X-Forwarded-For: 10.0.0.$i" \
    -d "{\"username\":\"ma-so-$i\",\"password\":\"sai-mat-khau-xyz\"}" \
    "https://$DOMAIN/api/auth/login"
done; echo
```

Kết quả mong đợi: 10 mã `401`, mã thứ 11 trở đi là `429`. Lý do: Caddy ghi đè `X-Forwarded-For` bằng IP thật của bạn, nên việc đổi header không làm tăng số lần thử.

Nếu lần thứ 11 không phải `429`:

1. Kiểm tra `FORWARDED_ALLOW_IPS` trong `docker-compose.yml` (phải là IP cố định của Caddy, `172.30.10.10`).
2. Kiểm tra `header_up X-Forwarded-For {remote_host}` trong `deploy/Caddyfile`.
3. Kiểm tra IP của Caddy: `docker network inspect elvnet`.

Kết quả thử này cũng để lại 20 lượt sai với tên tài khoản không tồn tại. Đó không ảnh hưởng tài khoản thật.

**10.5. Kiểm tra cookie đăng nhập.**

1. Mở `https://<DOMAIN>`, đăng nhập bằng tài khoản quản trị.
2. Mở công cụ nhà phát triển (F12), tab **Application** (Chrome, Edge) hoặc **Storage** (Firefox), mục **Cookies**.
3. Kết quả mong đợi: có cookie tên **`__Host-elv_session`**, cột **Secure** được đánh dấu. Cookie `csrf_token` cũng có mặt.

**10.6. Kiểm tra thu hồi phiên.** Mục đích: cookie cũ không dùng được sau khi đăng xuất.

1. Đăng nhập, sao chép giá trị cookie `__Host-elv_session` (trong công cụ nhà phát triển).
2. Bấm **Đăng xuất** trong ứng dụng.
3. Chạy lệnh (thay `GIÁ_TRỊ_COOKIE`):

   ```bash
   curl -sk -H "Cookie: __Host-elv_session=GIÁ_TRỊ_COOKIE" https://elv.congty.local/api/auth/me
   ```

Kết quả mong đợi: mã `401`, nội dung "Vui lòng đăng nhập để tiếp tục."

---

## 11. Xem log và trạng thái

Log của ứng dụng ghi ra stdout ở dạng JSON. Log không ghi nội dung request, mật khẩu, khóa API hay nội dung bản vẽ.

```bash
docker compose logs --tail=100 app       # 100 dòng gần nhất của ứng dụng
docker compose logs -f app               # theo dõi trực tiếp (Ctrl+C để thoát)
docker compose logs --tail=100 caddy     # log của proxy HTTPS
docker compose ps                        # trạng thái các container
```

Mỗi phản hồi của ứng dụng có header `X-Request-ID`. Khi báo lỗi, gửi kèm mã này để tìm trong log.

---

## 12. Dừng, khởi động, khởi động lại

```bash
docker compose stop          # dừng, giữ nguyên container và dữ liệu
docker compose start         # khởi động lại các container đã dừng
docker compose restart app   # khởi động lại riêng ứng dụng
docker compose down          # gỡ container, GIỮ dữ liệu trong volume
```

> **Cấm:** `docker compose down -v`. Lệnh này **xóa toàn bộ volume**, gồm CSDL, file tải lên và CA của Caddy. Không chạy lệnh này trên máy chủ đang dùng. Trước khi làm bất cứ việc gì có chữ `-v`, hãy sao lưu theo `docs/SAO-LUU-KHOI-PHUC.md`.

---

## 13. Lỗi khi khởi động

| Thông báo hoặc hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `Thiếu DOMAIN trong .env` | Chưa có `DOMAIN` trong `.env`. | Thêm `DOMAIN=...` rồi chạy lại `docker compose up -d`. |
| `Thiếu SECRET_KEY...` hoặc `SECRET_KEY quá ngắn` | `SECRET_KEY` trống hoặc dưới 32 ký tự. | Tạo khóa mới theo mục 4, rồi `docker compose up -d`. |
| `ENV=test chỉ dùng HTTP cục bộ` | Đặt `ENV=test` trong `.env`. | Đặt `ENV=production`. |
| `port is already allocated` cho cổng 80 hoặc 443 | Máy khác đang chiếm cổng. | Tìm tiến trình chiếm cổng (`sudo ss -ltnp` rồi tìm `:80` và `:443`), tắt đi, rồi chạy lại. |
| `app` hoặc `caddy` không `healthy` | Lỗi khi khởi động. | Xem log (mục 11). |

---

## 14. Chưa kiểm thử và các điểm cần xác nhận

Các mục sau **chưa được kiểm chứng** trên Docker thật. Người phụ trách triển khai cần kiểm tra và ghi kết quả vào mục 15.

- Image Docker build được hay không (build `Dockerfile` và `docker-compose.yml`).
- Healthcheck của Caddy (dùng `wget` trên image Alpine) và của `app`.
- `tls internal` cấp chứng chỉ cho `DOMAIN` và đường dẫn `root.crt` có đúng như mục 9.1 hay không.
- Kịch bản giới hạn đăng nhập ở mục 10.4 (kiểm chứng bằng test mô phỏng, chưa chạy thật).
- Chế độ mô phỏng bên trong container (dữ liệu mẫu đã được đưa vào image, kiểm tra bằng văn bản).
- Giới hạn bộ nhớ tiến trình con trên Linux (RLIMIT_AS). Chưa chạy thật trong container.
- Đọc DWG bằng công cụ thật. Image không có công cụ này.
- Docker Desktop trên Windows: IP người dùng bị đổi thành IP gateway, nên giới hạn tốc độ dùng chung cho cả nhóm.
- Gọi API Claude thật và tên model `claude-opus-5-5`.

Xem thêm `ASSUMPTIONS.md` mục 1, mục 6 và `PROGRESS.md` mục "Còn lại".

---

## 15. Sao lưu và khôi phục

Dữ liệu nằm trong các volume `db` (CSDL), `uploads` (file tải lên) và `exports` (file xuất, hiện chưa có chức năng xuất). Volume `caddy_data` chứa CA nội bộ. Hướng dẫn sao lưu, khôi phục và lịch chạy nằm trong [docs/SAO-LUU-KHOI-PHUC.md](docs/SAO-LUU-KHOI-PHUC.md).

Quy tắc tối thiểu: sao lưu trước mỗi lần nâng cấp, và thử khôi phục định kỳ trên máy khác.

---

## 16. Cập nhật phiên bản

Trước khi cập nhật:

1. Sao lưu (xem mục 15).
2. Ghi lại phiên bản hiện tại: `curl -sk https://<DOMAIN>/api/health`.
3. Thông báo người dùng: có thể phải đăng nhập lại.

Cập nhật:

```bash
cd /opt/elv-planner
git pull                             # hoặc chép bản mới vào thư mục (cách B mục 3)
docker compose up -d --build
docker compose ps                    # chờ healthy
curl -sk https://<DOMAIN>/api/health
```

Ứng dụng tự chạy migration CSDL khi khởi động. Không cần chạy lệnh migration tay.

**Lưu ý đăng nhập lại.** Khi nâng cấp qua migration `0002` (phiên bản mà các phiên đăng nhập cũ không còn tương thích), mọi người dùng phải đăng nhập lại. Đăng xuất, đổi mật khẩu, khóa tài khoản hoặc đổi vai trò cũng làm mất hiệu lực các phiên cũ. Phiên đăng nhập mặc định sống 12 giờ.

Nếu cập nhật lỗi, quay lại bản cũ bằng cách checkout đúng commit cũ và `docker compose up -d --build`. Dữ liệu được giữ nguyên, nhưng migration không tự quay ngược. Nếu cần quay ngược CSDL, khôi phục từ bản sao lưu.

---

## 17. Gỡ lỗi

Khi gặp lỗi, làm theo thứ tự:

1. `docker compose ps`: container nào không `healthy`?
2. `docker compose logs --tail=200 app` (và `caddy`).
3. Tra triệu chứng trong [docs/KHAC-PHUC-SU-CO.md](docs/KHAC-PHUC-SU-CO.md).
4. Nếu vẫn không được, gửi cho người phụ trách: đầu ra của bước 1, log có `X-Request-ID` của lỗi, phiên bản (từ `/api/health`). **Không gửi mật khẩu, `.env` hay file bản vẽ.**

---

## 18. Checklist trước khi cho nhân viên dùng

Đánh dấu từng ô sau khi làm xong. Ghi người kiểm tra và ngày.

- [ ] Máy chủ đúng yêu cầu (mục 1), IP cố định, cổng 80 và 443 mở trong mạng nội bộ.
- [ ] Docker và Compose hoạt động (mục 2a hoặc 2b).
- [ ] Mã nguồn đúng phiên bản đã duyệt (mục 3).
- [ ] `.env` đã điền đủ, `ENV=production`, `COOKIE_SECURE=true`, `SECRET_KEY` mới (ít nhất 32 ký tự), `.env` có quyền `600` (mục 4).
- [ ] Đã quyết định về `CLAUDE_API_KEY`: có dùng AI hay không. Nếu có, đã được công ty đồng ý gửi bản vẽ tới dịch vụ bên ngoài.
- [ ] Đã ghim digest image (mục 5).
- [ ] `docker compose up -d --build` chạy xong, `app` và `caddy` đều `healthy` (mục 6).
- [ ] Đã tạo ít nhất hai quản trị viên (mục 7). Mật khẩu lưu ở nơi an toàn, không ghi trong chat.
- [ ] Tên miền `DOMAIN` phân giải đúng từ máy người dùng (mục 8).
- [ ] `root.crt` đã cài trên máy người dùng và trình duyệt không còn cảnh báo (mục 9).
- [ ] `/api/health` trả `"status":"ok"` (mục 10.2 và 10.3).
- [ ] Kiểm tra giới hạn đăng nhập: 10 lần `401`, lần 11 là `429` (mục 10.4).
- [ ] Cookie `__Host-elv_session` có cờ Secure (mục 10.5).
- [ ] Thu hồi phiên: cookie cũ sau khi đăng xuất trả `401` (mục 10.6).
- [ ] Đã thử tải lên một file DXF mẫu và phân tích thành công (bước 1 của giao diện).
- [ ] Đã sao lưu lần đầu và thử khôi phục trên máy khác (mục 15, `docs/SAO-LUU-KHOI-PHUC.md`).
- [ ] Lịch sao lưu tự động đã bật (cron hoặc Task Scheduler).
- [ ] Người vận hành biết xem log, biết lệnh `docker compose down -v` là cấm.
- [ ] Người dùng đã có hướng dẫn: `docs/HUONG-DAN-SU-DUNG.md`.
- [ ] Phần "Chưa kiểm thử" (mục 14) đã được người phụ trách đánh giá và chấp nhận.
