# Sao lưu và khôi phục ELV Planner

Tài liệu này mô tả cách sao lưu dữ liệu ELV Planner, cách khôi phục, lịch chạy tự động và cách kiểm tra bản sao lưu còn dùng được.

> **Trạng thái.** Các script `scripts/backup.sh`, `scripts/restore.sh`, `scripts/backup.ps1`, `scripts/restore.ps1` do hq-coder viết sau. Tài liệu này viết theo thiết kế đã thống nhất. **Nếu thấy khác với tài liệu này, theo `--help` của script** (`scripts/backup.sh --help`). Sau khi script có sẵn, chạy thử một lần trên máy thử nghiệm trước khi dùng thật.

---

## 1. Cần sao lưu những gì

| Dữ liệu | Vị trí trong Docker | Bắt buộc | Ghi chú |
|---|---|---|---|
| Cơ sở dữ liệu (dự án, phiên bản, người dùng, nhật ký đăng nhập) | Volume `db`, file `/data/db/elv_planner.db` | Có | Chứa mật khẩu đã băm và toàn bộ mặt bằng. Phải sao lưu. |
| File tải lên (bản vẽ gốc, ảnh xem trước) | Volume `uploads`, `/data/uploads` | Có | Bản vẽ của khách hàng. Phải sao lưu. |
| File xuất | Volume `exports`, `/data/exports` | Có (dự phòng) | Hiện chưa có chức năng xuất. Thư mục trống. |
| File `.env` | Trên máy chủ, thư mục `elv-planner` | Có | Chứa `SECRET_KEY`, khóa API và cấu hình. Sao lưu riêng, không để chung với bản sao lưu dữ liệu. |
| CA nội bộ của Caddy | Volume `caddy_data`, `/data/caddy` | Nên có | Nếu mất, phải cài lại `root.crt` mới trên mọi máy người dùng. |

Script `backup.sh` theo thiết kế sao lưu ba mục đầu: CSDL, `uploads` và `exports`. `.env` và `caddy_data` sao lưu thủ công (mục 6).

Tên volume thường là `elv-planner_db`, `elv-planner_uploads`, `elv-planner_exports`, `elv-planner_caddy_data`. Kiểm tra tên thật bằng `docker volume ls`.

---

## 2. Sao lưu bằng script (Linux)

Trong thư mục `elv-planner` trên máy chủ:

```bash
BACKUP_DIR=/var/backups/elv-planner scripts/backup.sh
```

Ý nghĩa:

- `BACKUP_DIR`: thư mục đích, nơi lưu file sao lưu. **Đặt ngoài thư mục mã nguồn.** Thư mục này nên có quyền truy cập hạn chế (xem mục 7).
- Script tạo file `.tar.gz` có ngày giờ trong tên, ví dụ `elv-backup-2026-11-20-0200.tar.gz`.
- Script giữ **N bản mới nhất** trong `BACKUP_DIR` và xóa các bản cũ hơn. Giá trị N đặt trong script hoặc qua tham số. Xem `scripts/backup.sh --help`.

Kiểm tra kết quả:

```bash
ls -lh /var/backups/elv-planner/
tar -tzf /var/backups/elv-planner/elv-backup-*.tar.gz | head -20
```

Phải thấy đường dẫn của file CSDL và thư mục `uploads/`.

Yêu cầu với script: CSDL phải được sao lưu an toàn ngay cả khi ứng dụng đang chạy, không sao chép thẳng file `.db` đang ghi. Lưu ý: image Docker của ứng dụng không có lệnh `sqlite3`, nên không thể dùng lệnh `sqlite3 ... ".backup"` bên trong container. Xem `scripts/backup.sh --help` để biết script làm việc này bằng cách nào.

---

## 3. Sao lưu bằng script (Windows Server)

Mở PowerShell trong thư mục `elv-planner`:

```powershell
$env:BACKUP_DIR = "D:\SaoLuu\elv-planner"
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
```

Ý nghĩa giống bản Linux: `BACKUP_DIR` là thư mục đích, script giữ N bản mới nhất, tên file có ngày giờ.

---

## 4. Khôi phục (Linux)

> **Khôi phục sẽ thay thế dữ liệu hiện tại.** Trước khi làm, sao lưu trạng thái hiện tại (mục 2) để phòng khi cần quay lại.

Các bước:

1. **Thông báo người dùng** dừng làm việc.
2. **Dừng ứng dụng** để không ghi vào CSDL trong lúc khôi phục:

   ```bash
   cd /opt/elv-planner
   docker compose stop app
   ```

3. **Khôi phục** từ file sao lưu:

   ```bash
   scripts/restore.sh /var/backups/elv-planner/elv-backup-2026-11-20-0200.tar.gz
   ```

   Script đọc tham số là đường dẫn tới file `.tar.gz`. Xem `scripts/restore.sh --help` để biết script xác nhận trước khi ghi đè hay không.

4. **Khởi động lại ứng dụng:**

   ```bash
   docker compose start app
   docker compose ps          # chờ app đạt healthy
   curl -sk https://<DOMAIN>/api/health
   ```

   Kết quả mong đợi: `"status":"ok"`.

5. **Kiểm tra bằng đăng nhập.** Đăng nhập bằng tài khoản quản trị. Mở một dự án bất kỳ, kiểm tra mặt bằng và file xem trước.

Lưu ý:

- Sau khôi phục, phiên đăng nhập có thể không còn hiệu lực. Người dùng đăng nhập lại.
- Nếu `SECRET_KEY` trong `.env` đã đổi kể từ lúc sao lưu, phiên cũ cũng không dùng được. Dữ liệu vẫn nguyên vẹn.
- Không cần khôi phục `.env` cùng dữ liệu, trừ khi `.env` đã mất.

---

## 5. Khôi phục (Windows Server)

```powershell
cd D:\elv-planner
docker compose stop app
powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 "D:\SaoLuu\elv-planner\elv-backup-2026-11-20-0200.tar.gz"
docker compose start app
docker compose ps
```

Các bước kiểm tra giống mục 4.5.

---

## 6. Sao lưu thủ công phần không nằm trong script

**File `.env`:** chép ra nơi an toàn, mã hóa, không để trong thư mục dự án:

```bash
cp /opt/elv-planner/.env /root/luu-tru/elv-env-$(date +%F).env
chmod 600 /root/luu-tru/elv-env-*.env
```

**CA nội bộ của Caddy** (`caddy_data`): lấy lại `root.crt` là đủ để các máy đã cài tiếp tục tin. Lấy file gốc để lưu lại:

```bash
cd /opt/elv-planner
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt /root/luu-tru/elv-root.crt
```

Nếu cần giữ nguyên CA (không phải cài lại trên mọi máy), phải sao lưu toàn bộ volume `caddy_data`. Việc này làm thủ công bằng Docker, không nằm trong script. Hỏi người phụ trách trước khi làm.

---

## 7. Lịch chạy tự động

### 7.1. Linux (cron)

Mở crontab của người dùng có quyền Docker:

```bash
crontab -e
```

Thêm dòng (chạy lúc 2 giờ sáng mỗi ngày):

```cron
0 2 * * * cd /opt/elv-planner && BACKUP_DIR=/var/backups/elv-planner scripts/backup.sh >> /var/log/elv-backup.log 2>&1
```

Kiểm tra cron đã chạy:

```bash
tail -n 50 /var/log/elv-backup.log
```

Ghi chú: file log không được chứa nội dung bản vẽ hay mật khẩu. Script chỉ ghi tên file và kết quả.

### 7.2. Windows Server (Task Scheduler)

1. Mở **Task Scheduler**, chọn **Create Task** (không phải Basic Task).
2. Tab **General**: đặt tên `ELV Planner - Sao lưu`, chọn **Run whether user is logged on or not**.
3. Tab **Triggers**: **New**, chọn **Daily**, giờ 02:00.
4. Tab **Actions**: **New**, chọn **Start a program**:
   - Program: `powershell.exe`
   - Arguments: `-ExecutionPolicy Bypass -File "D:\elv-planner\scripts\backup.ps1"`
   - Start in: `D:\elv-planner`
5. Tab **Settings**: chọn **Stop the task if it runs longer than** 2 giờ.
6. Bấm OK, nhập mật khẩu người dùng có quyền Docker.

Biến `BACKUP_DIR` đặt trong Task Scheduler bằng cách thêm vào tham số, hoặc đặt cố định trong `backup.ps1` theo `--help` của script.

---

## 8. Giữ bản sao lưu bao nhiêu và ở đâu

- **Giữ tối thiểu 7 bản gần nhất** trên máy chủ. Script giữ N bản mới nhất (xem mục 2).
- **Sao chép ra ngoài máy chủ** ít nhất một bản mỗi tuần: ổ đĩa mạng, ổ ngoài đặt ở nơi khác, hoặc kho sao lưu của công ty.
- **Giữ ít nhất một bản cũ** (ví dụ mỗi tháng một bản) để phòng khi lỗi chỉ phát hiện sau nhiều tuần.
- Tính dung lượng: đo dung lượng một bản sau vài tuần sử dụng, rồi nhân với N và số bản ngoài máy chủ. Kiểm tra dung lượng trống thường xuyên.

---

## 9. Kiểm tra khôi phục định kỳ

Sao lưu chưa được kiểm tra thì chưa đáng tin. Làm ít nhất ba tháng một lần:

1. Lấy bản sao lưu mới nhất.
2. Khôi phục trên **máy thử nghiệm** (không phải máy đang dùng thật). Có thể là một VM tạm có Docker.
3. Kiểm tra:
   - `docker compose ps` báo `healthy`.
   - `/api/health` trả `"status":"ok"`.
   - Đăng nhập được bằng tài khoản quản trị.
   - Mở một dự án, kiểm tra mặt bằng và xem trước một bản vẽ.
4. Ghi kết quả vào sổ vận hành: ngày, bản được dùng, người kiểm tra, kết quả.
5. Xóa môi trường thử nghiệm sau khi kiểm tra xong.

Nếu một bước thất bại, báo người phụ trách ngay. Bản sao lưu đó không dùng được.

---

## 10. Bảo mật file sao lưu

File sao lưu chứa:

- Bản vẽ và mặt bằng của công trình (có thể thuộc khách hàng).
- Tên đăng nhập và mật khẩu đã băm (Argon2id).
- Nhật ký đăng nhập và nhật ký hành động.

Vì vậy:

- **Không đưa file sao lưu lên kho mã.** Đường dẫn `BACKUP_DIR` phải nằm ngoài thư mục `elv-planner`. Ghi chú: `.gitignore` hiện chặn `*.bak`, `*.dump`, `*.key` và `*.pem`, nhưng **chưa chặn `*.tar.gz`**. Đừng đặt bản sao lưu trong thư mục dự án.
- **Hạn chế quyền truy cập** thư mục sao lưu. Trên Linux: `chmod 700` và chủ sở hữu là người vận hành.
- **Mã hóa file** trước khi chuyển ra ngoài máy chủ. Ví dụ với GPG:

  ```bash
  gpg --symmetric --cipher-algo AES256 elv-backup-2026-11-20-0200.tar.gz
  ```

  Lưu mật khẩu giải mã ở nơi khác, không cùng chỗ với file.
- **Không gửi bản sao lưu qua email hay chat.**
- **Xóa bản sao lưu cũ** theo đúng chính sách của công ty. Không giữ mãi.
- Ghi nhận ai có quyền khôi phục.

---

## 11. Khi cần khôi phục gấp

1. Dừng ứng dụng: `docker compose stop app`.
2. Lấy bản sao lưu gần nhất đã biết là tốt (mục 9 gợi ý bản đã kiểm tra).
3. Làm theo mục 4.
4. Ghi lại: thời điểm sự cố, bản đã dùng, dữ liệu nào bị mất (nếu có).
5. Báo người dùng. Các thay đổi sau thời điểm sao lưu có thể cần nhập lại thủ công.
