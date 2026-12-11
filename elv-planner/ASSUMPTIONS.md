# Giả định của ELV Planner

Tài liệu này ghi các giả định đang dùng. Mỗi giả định cần được xác nhận trước khi dùng cho báo giá hoặc bản vẽ thật. Cập nhật file này khi thay đổi giả định.

## 1. Tổ chức thư mục và triển khai

- **Mã nằm trong thư mục con `elv-planner/`.** Thư mục gốc `D:\claude\claude-hq` không trống (chứa app khác), nên không đặt mã ở gốc và không sửa app khác.
- **Một máy chủ nội bộ, một tiến trình uvicorn.** Tác vụ dọn file và khóa đăng nhập được thiết kế cho một worker. Nếu chạy nhiều worker, mỗi worker sẽ chạy một tác vụ dọn file riêng (việc dọn là idempotent nhưng lặp công việc). Khóa đăng nhập lưu trong CSDL nên vẫn đúng với nhiều worker.
- **HTTPS bằng Caddy với `tls internal`.** Chứng chỉ do CA nội bộ của Caddy cấp. Máy người dùng cần tin CA đó, hoặc đổi sang chứng chỉ của công ty.
- **Docker chưa được kiểm chứng.** Máy phát triển không có Docker, nên `Dockerfile` và `docker-compose.yml` chỉ là khung đã viết, chưa build và chưa chạy. Gói libredwg chưa được xác minh trong apt của Debian (python:3.12-slim), nên Dockerfile bỏ qua bước cài này. Cần kiểm tra trên máy có Docker trước khi triển khai.

## 2. Người dùng và xác thực

- **Tài khoản nội bộ (LocalProvider).** Người dùng đăng nhập bằng tên đăng nhập và mật khẩu lưu trong CSDL. Không có tài khoản hay mật khẩu mặc định. Admin đầu tiên tạo bằng `python -m app.create_admin`.
- **Lớp xác thực có interface `AuthProvider`.** SSO hoặc LDAP sẽ triển khai cùng interface, chưa làm trong giai đoạn A.
- **Phiên đăng nhập là cookie ký (itsdangerous) có thu hồi phía server.** Token chứa `uid` và `sv` (`users.session_version`). Đăng xuất, đổi mật khẩu, khóa tài khoản hoặc đổi vai trò tăng `session_version`, nên mọi token cũ (kể cả cookie đã sao chép) mất hiệu lực ngay. Đăng xuất hiện tại vô hiệu hóa MỌI phiên của người dùng đó trên mọi thiết bị (chủ ý, vì không lưu danh sách phiên riêng). Cookie tên `__Host-elv_session` khi `COOKIE_SECURE=true`, và `elv_session` khi chạy HTTP cục bộ. Migration 0002 làm mọi phiên cũ (không có `sv`) hết hiệu lực khi nâng cấp. Mỗi request vẫn kiểm tra tài khoản còn hoạt động và vai trò hiện tại.
- **Khóa tạm đăng nhập theo cặp (tài khoản, IP).** Sau 5 lần sai trong 15 phút thì khóa. Lượt bị khóa không được ghi thêm, nên khóa tự hết sau 15 phút kể từ lần sai thứ 5. Thành công sẽ reset bộ đếm. Khóa theo cặp để một IP dùng chung trong văn phòng (NAT) không khóa cả nhóm. Đổi lại, kẻ tấn công đổi IP vẫn thử được, nên có thêm giới hạn tốc độ theo IP (10 lần/phút cho đăng nhập).
- **Khóa tạm theo tài khoản (mọi IP).** 20 lần sai trong 60 phút (`ACCOUNT_LOCK_MAX_FAILURES`, `ACCOUNT_LOCK_WINDOW_MINUTES`) thì khóa tạm tài khoản cho mọi IP, kể cả khi nhập đúng mật khẩu. Tên không tồn tại cũng bị đếm, nên thông báo không lộ tài khoản có thật. Rủi ro đã chấp nhận: người khác có thể cố tình thử sai để khóa tạm tài khoản của người dùng thật. Thông báo khóa lấy đúng số phút từ cấu hình. Lượt đăng nhập cũ được xóa định kỳ (tác vụ mỗi giờ).
- **Thông báo lỗi đăng nhập không lộ tài khoản.** Sai tài khoản và sai mật khẩu cùng một thông báo và cùng mã 401. Khóa tạm áp dụng cả với tài khoản không tồn tại, nên thông báo khóa cũng không lộ sự tồn tại.
- **Mật khẩu băm bằng Argon2id** (tham số mặc định của argon2-cffi). Chỉ môi trường `ENV=test` mới dùng tham số nhẹ để chạy test nhanh.
- **Tên đăng nhập đổi so với tài liệu CSDL.** `db_models.md` ghi `email` và `display_name`. Hợp đồng API dùng `username` và `full_name`, nên mã theo hợp đồng. Tên đăng nhập chỉ gồm chữ không dấu, số, dấu chấm, gạch dưới, gạch ngang, từ 3 đến 64 ký tự.
- **Vai trò.** `admin` xem và sửa được mọi dự án, quản lý người dùng. `user` chỉ thấy dự án của mình. Không tồn tại dự án của người khác đối với `user` (trả 404).
- **Admin không được tự khóa hoặc tự hạ quyền** chính tài khoản của mình (trả 400).

## 3. Cơ sở dữ liệu

- **SQLite là mặc định** (`<DATA_DIR>/elv_planner.db`), bật WAL, khóa ngoại và busy_timeout. Phù hợp ít người dùng đồng thời trên một máy chủ. PostgreSQL bật bằng `DATABASE_URL`, cùng mã model và migration.
- **Thêm cột ngoài `db_models.md`:**
  - `projects.building_type`: loại công trình cho danh sách dự án.
  - `projects.form_inputs_json`: biểu mẫu nhập liệu. Lưu trực tiếp trên dự án và không tạo phiên bản, vì hợp đồng API tách `form_inputs` khỏi `plan`.
- **Mỗi thay đổi mặt bằng HOẶC thiết kế tạo một phiên bản mới.** Yêu cầu nói "mỗi lần lưu plan thay đổi thì tạo phiên bản mới". Giả định mở rộng: thiết kế cũng thuộc về phiên bản, để khôi phục một phiên bản đưa lại cả mặt bằng lẫn thiết kế tương ứng. Đổi tên dự án và đổi biểu mẫu không tạo phiên bản.
- **Khôi phục phiên bản tạo phiên bản mới** (không sửa bản cũ), đúng nguyên tắc bất biến trong `db_models.md`.
- **Xóa dự án là xóa mềm** (`deleted_at`). Xóa file tải lên của dự án khi xóa dự án.
- **`owner` trong danh sách và chi tiết dự án là họ và tên** (chuỗi), không phải đối tượng. Giao diện có thể đổi sau nếu cần thêm thông tin.
- **Migration đầu tiên** `0001_schema_ban_dau.py` được sinh từ model rồi sửa tay để thêm khóa ngoại vòng `projects.current_version_id` sau khi tạo `project_versions`.
- **Không có bảng `sessions`.** Thu hồi phiên dùng `users.session_version` (mục 2). Bảng `ai_quota_daily` (bộ đếm hạn mức AI theo ngày) được thêm ở migration 0002. Bảng file tải lên và bảng dự án riêng lẻ chưa có.

## 4. Mô hình AI và dữ liệu kỹ thuật

- **Mô hình `claude-opus-5-5`** là giá trị mặc định (`CLAUDE_VISION_MODEL`). Giá trị này được ghi nhận là hợp lệ theo tài liệu chính thức trong đầu vào của hq-data. Giai đoạn A chưa gọi API nên chưa kiểm chứng lại bằng lệnh gọi thật.
- **Hạn mức AI mỗi người dùng mỗi ngày** (mặc định 50 lượt, tính theo UTC). Mỗi ô ảnh gửi đi là một lượt: ảnh một ô tốn 1 lượt, ảnh nhiều ô tốn đúng số ô (tối đa 12). Lượt được trừ TRƯỚC khi gọi, theo số ô sẽ gửi, bằng UPDATE có điều kiện (`used + units <= LIMIT`), nên nhiều yêu cầu đồng thời không vượt hạn mức (có test 30 luồng). Lỗi do upstream (5xx, 429, timeout, khóa hoặc model không hợp lệ) thì hoàn lượt cho ô đó và mọi ô chưa gửi. Ô model đã trả lời (kể cả JSON hỏng) vẫn bị tính. Dòng `ai_usage` có cột `units` để lưu vết chi phí đúng số lượt thực tính (migration 0004).
- **Quy chuẩn TCVN.** TCVN 9208:2012 thực chất áp dụng cho công trình công nghiệp. Nhà ở và công trình công cộng dùng TCVN 9207:2012. Khoảng cách cáp điện và cáp mạng, cùng tỉ lệ lấp đầy ống, KHÔNG xác minh được từ hai TCVN này. Các giá trị đó tạm dựa trên TIA-568/569 và giả định, cần đối chiếu lại với tiêu chuẩn đã ban hành.
- **DORI và FOV dùng con số bảo thủ** theo giả định, chưa đối chiếu với tài liệu của hãng camera. Đánh dấu `assumed: true` trong `rules.json`.
- **Giới hạn kỹ thuật lấy từ brief:** camera dome 100°, camera thân 90°, 1 AP cho 100 đến 150 m², 90 m cho kênh Cat6, thùng cáp 305 m, NVR dự phòng 20%. Các giá trị khác là giả định.

## 5. Tệp và định dạng

- **pypdfium2 thay PyMuPDF** vì PyMuPDF dùng giấy phép AGPL. pypdfium2 dùng giấy phép Apache-2.0/BSD, đi kèm binary PDFium.
- **ezdxf 1.4.5** đọc và ghi DXF thuần Python. Không cần cài phần mềm ngoài.
- **Tên layer DXF** giữ đúng yêu cầu có dấu cách. Rủi ro tương thích: AutoCAD và một số phần mềm xử lý tên layer có khoảng trắng không nhất quán. Giai đoạn A chưa xuất DXF. Khi làm xuất DXF cần thử mở trên AutoCAD trước khi cam kết.
- **Giới hạn tải lên 25 MB** (`UPLOAD_MAX_MB`). Endpoint tải lên chưa có trong giai đoạn A. Caddy cũng giới hạn 30 MB ở tầng proxy.
- **Body của API tối đa 2 MB** (`API_JSON_MAX_KB`), kiểm tra ở middleware trước khi parse, kể cả khi thiếu Content-Length. Độ sâu lồng nhau tối đa 50 cấp (trả 422) áp dụng cho MỌI body không phải multipart, kể cả text/plain, form hay body không khai Content-Type. Mỗi dự án giữ tối đa 50 phiên bản (`MAX_VERSIONS_PER_PROJECT`): vượt thì xóa bản cũ nhất, không bao giờ xóa bản hiện tại. Xóa file dự án chỉ diễn ra sau khi commit.
- **Thời gian lưu file tải lên 90 ngày** (`RETENTION_DAYS`). Tác vụ dọn chạy mỗi giờ và xóa theo thời điểm sửa cuối của file.

## 6. Bảo mật và vận hành

- **CSRF theo mô hình double-submit.** Cookie `csrf_token` (đọc được bằng JavaScript) và header `X-CSRF-Token` phải khớp trên mọi POST, PUT, PATCH, DELETE. Đăng nhập không cần token nhưng bắt buộc Origin hợp lệ. Origin sai bị từ chối trên mọi yêu cầu thay đổi dữ liệu.
- **CORS và Origin chỉ cho tên miền nội bộ** lấy từ `DOMAIN` (cộng `CORS_ORIGINS` nếu có).
- **Log JSON ra stdout, không ghi nội dung.** Chỉ ghi phương thức, đường dẫn (không có chuỗi truy vấn), mã trạng thái, thời gian xử lý và mã request. Không ghi thân request, mật khẩu, khóa API, token hay nội dung bản vẽ. Lỗi không mong muốn chỉ ghi tên lớp lỗi. Test kiểm tra mật khẩu không xuất hiện trong log.
- **Tài liệu API (`/api/docs`) tắt khi `ENV=production`.**
- **Giới hạn tốc độ đếm theo IP thật, chỉ tin proxy đã biết.** Caddy ghi đè `X-Forwarded-For` bằng IP TCP thật (`header_up`, không nối thêm). Uvicorn chỉ đọc header này khi kết nối đến từ IP cố định của Caddy (`FORWARDED_ALLOW_IPS=172.30.10.10`, subnet `172.30.10.0/24`). Trước đây `FORWARDED_ALLOW_IPS="*"` cho phép client tự đặt IP và xóa bộ đếm. Kiểm chứng: `backend/tests/test_proxy_trust.py` (mô phỏng: 20 lần sai với X-Forwarded-For khác nhau, lần 11 là 429) và bước thủ công trong DEPLOY.md mục 5 (cần Docker để chạy thật).
- **CORS, ENV và SECRET_KEY.** `CORS_ORIGINS` không chấp nhận `*` (API dùng cookie) và chỉ nhận `https://...`. `http://localhost` chỉ dùng khi `ENV=development` hoặc `test`. `ENV=test` bắt buộc `COOKIE_SECURE=false` và `DOMAIN=localhost`. `SECRET_KEY` bắt buộc trong mọi môi trường. Test tự sinh khóa ngẫu nhiên, không có khóa cố định trong mã.
- **Quyền chạy container.** App chạy read-only với tmpfs `/tmp`, bỏ hết capability, `no-new-privileges`. Caddy bỏ hết capability và chỉ thêm `NET_BIND_SERVICE`. Chi tiết và việc ghim digest: DEPLOY.md.
- **Health check `/api/health` không cần đăng nhập** và chỉ trả trạng thái CSDL cùng phiên bản.

## 7. Kiểm thử

- **Test dùng SQLite tạm và thư mục tạm.** Biến môi trường trong `conftest.py` đặt trước khi import app. Không có mật khẩu thật trong mã. Mật khẩu trong test chỉ là chuỗi kiểm thử.
- **Coverage tối thiểu 80%** theo `ecc:tdd-workflow`. Kết quả hiện tại được báo cáo trong phần kết quả của giai đoạn A.

## 8. Giai đoạn B: nhập mặt bằng

- **Đơn vị DXF.** Có `$INSUNITS` (mm, cm, m, inch, foot) thì dùng đúng hệ số. Nếu bằng 0, đoán theo số đo kích thước (DIMENSION) và phạm vi bản vẽ (ưu tiên mm, rồi cm, rồi m). Không đoán được thì mặc định mm. Mọi trường hợp đoán đều đặt `scale.assumed = true`, cảnh báo `units_guessed`, và đánh dấu `needs_confirmation` cho phòng và tường.
- **Kiểm tra chéo đơn vị.** `$INSUNITS` khai báo phải khớp với dữ liệu thật: trung vị số đo DIMENSION nằm trong 0,3 m đến 30 m và phạm vi bản vẽ (gồm cả khung tên) trong 2 m đến 200 m. Các ngưỡng này là giả định. Nếu mâu thuẫn, thử lần lượt mm, cm, m, inch, foot và lấy đơn vị đầu tiên hợp lý (cảnh báo `units_corrected`, `scale.assumed = true`, mọi phòng và tường cần xác nhận). Không đơn vị nào hợp lý thì giữ khai báo và cảnh báo `units_suspect`. Ca gốc: căn hộ vẽ bằng mm nhưng khai báo inch (`$INSUNITS` = 1) làm mọi số đo bị nhân 25,4. Giới hạn: bản vẽ không có số đo nào và phạm vi nằm trong ngưỡng thì không phát hiện được khai báo sai; cm khai nhầm thành mm với nhà nhỏ cũng có thể lọt.
- **Tường từ DXF.** Đa giác khép kín hình chữ nhật thì lấy đường tâm và độ dày theo cạnh ngắn. Hai nét song song cách 50 đến 600 mm và chồng lấn được ghép thành một tường có độ dày đo được. Nét đơn không ghép được dùng độ dày mặc định 100 mm, là giả định (`thickness_mm` trong `assumed_fields`). Vật liệu mặc định `gach` là giả định.
- **Phòng từ DXF.** Nhãn phòng là TEXT/MTEXT có từ khóa tiếng Việt (xem `room_types.py`). Tên được làm sạch: bỏ ký tự điều khiển và định dạng hai chiều (bidi). Nếu nhãn nằm trong đa giác khép kín ở lớp sân/ngoài trời thì dùng đa giác đó, và chỉ lớp sân được gán loại ngoài trời. Ngược lại: lưới 50 mm, cửa là vách kín, loang từ điểm đặt nhãn. Loang thoát ra ngoài (chạm biên lưới hoặc quá 400 m²) thì dùng hình chữ nhật quanh nhãn, đánh dấu `room_fallback` và cần xác nhận.
- **Diện tích phòng DXF là THÔNG THỦY (lòng trong tường).** Phòng chỉ gồm các ô lòng phòng, không lấn vào tường. Sau đó mỗi cạnh vuông góc được đưa về MÉP TRONG của tường đỡ (tâm tường cộng hoặc trừ nửa độ dày, theo phía của phòng). Cạnh không tìm được tường đỡ (hở, sát cửa) giữ theo lưới 50 mm, sai số tối đa khoảng 25 mm mỗi cạnh. Phòng có lỗ (cột, khoảng trống) không co cạnh, diện tích tính theo ô. Phòng có cạnh xiên cũng giữ theo lưới.
- **Mẫu vẫn là tâm tường.** `samples/*.plan.json` lưu tọa độ tâm tường, nên diện tích trong mẫu là tâm tường, không phải thông thủy (đo được: DXF thấp hơn số tâm tường từ 0,5 đến 1,8 m² mỗi phòng; Phòng ngủ 1 thấp hơn 1,18 m²). Test `tests/test_dxf_thong_thuy.py` suy ra diện tích thông thủy của mẫu từ hình học (co mỗi cạnh vào nửa độ dày tường đỡ) rồi so với DXF, dung sai 1% (cộng 0,02 m²). Chế độ mô phỏng vẫn hiện diện tích tâm tường. Đây là chênh lệch đã biết và không sửa dữ liệu mẫu.
- **Cửa và cửa sổ từ DXF.** Cung ARC trên lớp cửa, với nét cánh cửa bắt đầu ở tâm cung, cho cửa đi: vị trí đóng là đầu cung lệch 90° so với cánh. Ba nét song song cùng chiều dài trong bề dày tường được coi là cửa sổ. Khối (INSERT) có tên chứa cửa, window, cua so cũng được nhận, bề rộng mặc định 900 mm (giả định). Cánh cửa không dùng làm vật cản.
- **Tầng trong DXF.** Các nhóm tường cách nhau không quá 3 m là một tầng. Cao độ đọc từ nhãn "TẦNG n - cao độ X mm". Không có nhãn thì cao độ 0 (giả định).
- **Kích thước DIMENSION.** Chỉ đọc các thực thể DIMENSION (giá trị đo do ezdxf tính). Số trên TEXT không được coi là kích thước vì không có điểm đo.
- **Tỉ lệ pixel sang mm (ảnh và PDF).** Tỉ lệ = số đo mm / khoảng cách pixel của từng cặp số đo, lấy trung vị sau khi loại ngoại lai bằng MAD (ngưỡng 3.5 modified z-score, cần ít nhất 3 mẫu). Độ phân tán = MAD chuẩn hóa / trung vị, cảnh báo trên 5%. Chỉ một mẫu thì vẫn dùng nhưng cần xác nhận. Không có số đo nào thì dùng tỉ lệ giả định 25 mm/px và cảnh báo `ai_scale_default`. Người dùng có thể nhập `known_scale_mm_per_px` để thay thế.
- **Tọa độ pixel sang mm.** x_mm = x_px × tỉ lệ, y_mm = (chiều cao ảnh − y_px) × tỉ lệ, để gốc tọa độ ở góc dưới-trái như DXF.
- **Ảnh lớn được cắt ô.** Cạnh dài trên 2576 px thì gửi ảnh tổng (thu nhỏ) và các ô cắt ở độ phân giải gốc, chồng lấn 10%. Ô giữ nguyên độ phân giải nên khoảng cách pixel vẫn đúng tỉ lệ. Tối đa 12 lượt gọi cho một ảnh. Ảnh được GIẢI MÃ và cắt ô trong tiến trình con (tác vụ `image-tiles`); tiến trình API chỉ đọc các PNG ô. Kết quả các ô được gộp, phòng trùng tên ở gần nhau chỉ giữ một lần.
- **Số liệu AI không tin thô.** Diện tích phòng được tính lại từ đa giác. Nếu diện tích ghi lệch trên 10% so với hình thì dùng hình và cảnh báo `area_mismatch`. Độ tin cậy được kẹp tối đa 0,9 cho phòng, kích thước, tường và cửa. MỌI phòng do AI tạo ra có `needs_confirmation = true`. Phòng AI không được mang loại ngoài trời (sân, ngoài trời), vì loại đó bỏ qua kiểm tra khép tường: loại bị đổi thành `khac`, kèm cảnh báo `room_type_adjusted`. Giá trị ngoài miền bị loại: số đo ngoài (0; 1e6] mm, tỉ lệ ngoài [0,001; 1000] mm/px (coi như không có số đo), tọa độ ngoài [-20%, +120%] kích thước ảnh. JSON lồng quá sâu (RecursionError) được đổi thành lỗi tiếng Việt. Câu lệnh gửi model yêu cầu diện tích theo lòng thông thủy.
- **Hạn mức AI.** Xem mục 4. Lượt trừ theo số ô gửi đi và hoàn lượt khi lỗi upstream. Mỗi người dùng chỉ có một phân tích AI tại một thời điểm (429 nếu đang có một phân tích khác). Toàn máy chủ tối đa `AI_MAX_CONCURRENT` phân tích (mặc định 4, chờ tối đa 2 giây rồi 429). Thời hạn cho cả một lần phân tích là `AI_REQUEST_DEADLINE_S` (mặc định 180 giây): hết hạn thì dừng, các ô chưa gửi không bị tính. Client Claude: thời chờ 60 giây mỗi lần gọi, thử lại tối đa 1 lần. Chế độ mô phỏng không trừ lượt.
- **Chế độ mô phỏng.** Bật khi `CLAUDE_API_KEY` trống hoặc `ELV_MOCK_AI=1`, hoặc khi yêu cầu có `mock`. Kết quả lấy từ `samples/*.plan.json`, có `source = "mock"` và cảnh báo `mock_data`, không trừ hạn mức.
- **Model.** `CLAUDE_VISION_MODEL` mặc định `claude-opus-5-5` (theo brief). Nếu API báo model không hợp lệ hoặc không có quyền, trả 502 tiếng Việt, kèm gợi ý thử `claude-sonnet-5-5`. Chưa gọi API thật trong giai đoạn này, nên chưa kiểm chứng tên model.
- **Khóa API và log.** Khóa chỉ đọc từ môi trường. Lỗi SDK được đổi thành thông báo cố định, không nối chi tiết lỗi (có thể chứa khóa hoặc nội dung). Nội dung ảnh và khóa không bao giờ vào log.
- **Tiến trình con cho file không tin cậy.** DXF (kiểm tra, đọc), PDF (kiểm tra số trang, render), ảnh (kiểm tra số điểm ảnh, giải mã và cắt ô cho AI) và chuyển DWG chạy trong tiến trình con `python -I`, thư mục làm việc tạm riêng, chỉ nhận biến môi trường tối thiểu (không có khóa API, SECRET_KEY, DATABASE_URL). Giới hạn (`app/analysis/procs.py`): thời gian (`WORKER_TIMEOUT_S`); bộ nhớ (`WORKER_MEMORY_MB` và `CONVERTER_MEMORY_MB`, mặc định 768 MB, thấp hơn `mem_limit` 1 GB của container). Trên Linux đó là RLIMIT_AS. Trên Windows đó là Job Object qua ctypes với ProcessMemoryLimit. Số tiến trình: ActiveProcessLimit của Job Object, bằng 2 cho worker (trên venv Windows, `python.exe` là trình khởi chạy và tạo thêm một tiến trình) và 16 cho công cụ DWG. Đồng thời: `WORKER_MAX_CONCURRENT` (mặc định 2) trên toàn máy chủ, vượt thì 429. Hết giờ thì diệt cả cây tiến trình: TerminateJobObject cộng taskkill /T trên Windows, killpg trên Linux. Trên Linux còn đặt RLIMIT_CORE=0, RLIMIT_NOFILE=256, và nếu máy chủ chạy bằng root thì hạ xuống user nobody. Hạn chế: xem mục 10.
- **Giới hạn đọc file.** DXF tối đa 20 MB (`DXF_MAX_MB`) và 200 000 thực thể (`DXF_MAX_ENTITIES`), đếm bằng iterator dừng ngay khi vượt. Ngân sách công việc trong trình đọc DXF: 200 000 thực thể xử lý, 1 000 000 đỉnh, 60 triệu thao tác lưới, 40 giây. Vượt thì báo 422 "quá phức tạp" hoặc "quá lâu". Đầu ra không quá 5 000 tường, 1 000 phòng, 5 000 cửa, 5 000 kích thước và 200 cầu thang mỗi tầng (`app/analysis/limits.py`, khớp `plan.schema.json`). Ảnh tối đa 40 triệu điểm ảnh, kiểm tra trước khi giải mã. PDF tối đa 5 trang. Trang xem trước render với scale = min(1,5; 1600 / cạnh lớn nhất). Trang phân tích tối đa 2576 px. Mỗi lần trả về tối đa 200 cảnh báo (mục cuối tóm tắt số còn lại).
- **Kiểm tra tải lên.** Đuôi phải thuộc danh sách, và nội dung phải khớp đuôi. DXF phải có dòng `0 / SECTION` và phần HEADER (có `$ACADVER`) trong 4 KB đầu. Không có chữ ký thì từ chối, không thử chế độ phục hồi. DXF nhị phân không hỗ trợ. DWG: "AC10xx". PDF: "%PDF-". PNG và JPG: chữ ký. Content-Type do trình duyệt gửi không được tin. Tên gốc chỉ giữ tên file (bỏ thư mục, ký tự điều khiển, cắt 120 ký tự). File lưu với mã ngẫu nhiên 32 ký tự hex trong `DATA_DIR/uploads/<project_id>/`. Ghi qua tệp tạm rồi đổi tên. File `<mã>.json` được ghi cuối cùng và là dấu hiệu file đã sẵn sàng. Lỗi bất kỳ giữa chừng thì xóa mọi file có tiền tố mã. Tải lên chạy trong threadpool, không chặn event loop.
- **DWG.** Mặc định TẮT ở production (không đặt `DWG_CONVERSION_ENABLED` và `ENV=production`). Ở test và development mặc định bật. Đặt `DWG_CONVERSION_ENABLED=true` để bật rõ ràng ở production. Khi tắt, tải lên DWG trả 422 kèm hướng dẫn xuất DXF. Khi bật mà không có công cụ thì trả 422 kèm hướng dẫn cài hai cách: ODA File Converter (`ODA_CONVERTER_PATH`) hoặc LibreDWG (`dwg2dxf` trên PATH). Công cụ chuyển chạy với môi trường tối thiểu, thư mục tạm riêng, giới hạn bộ nhớ và thời gian như worker, và diệt cả cây tiến trình khi hết giờ. Kết quả ghi qua tệp tạm rồi đổi tên. **Chưa thử DWG thật trên máy này** (không có ODA hay dwg2dxf).
- **Xem trước.** Ảnh xem trước PNG tối đa 1600 px, vẽ từ nét DXF hoặc thu nhỏ từ ảnh/PDF. Phục vụ với CSP `default-src 'none'`, `nosniff`, `private`.
- **Kiểm tra plan (`POST /api/plan/validate`).** Lỗi schema là `error`. Các kiểm tra logic là `warning`: cạnh phòng dài trên 300 mm không có tường đỡ (`tuong_chua_khep`), cửa lệch khỏi tường (`cua_ngoai_tuong`), cửa tham chiếu tường không tồn tại (`cua_khong_co_tuong`), diện tích ghi lệch trên 5% so với hình (`dien_tich_lech`).
- **Không tự lưu đè mặt bằng.** `analyze` chỉ trả kết quả. Frontend lưu bằng `PUT /api/projects/{id}`.
- **Chế độ mô phỏng trong Docker chưa chạy được.** `.dockerignore` loại `samples/`, nên ảnh Docker không có file mẫu. Khi đó chế độ mô phỏng trả 502 "Không tìm thấy dữ liệu mô phỏng". Muốn dùng trong container cần đưa `samples/*.plan.json` vào image (chưa làm, cần quyết định của người phụ trách triển khai).

## 9. Nối backend và giao diện: bản vẽ mẫu, lưu phân tích, Docker (đợt tích hợp)

Quyết định: **backend là phía quyết định**. Giao diện đổi theo hợp đồng này, không ngược lại.

- **Bản vẽ mẫu không cần tải lên.** `POST /api/projects/{id}/analyze` nhận đúng hai mã trong danh sách trắng `app/analysis/samples.py`: `sample-nha-o-1-tang`, `sample-showroom-2-tang`. Không nhận đường dẫn tự do. Mã mẫu luôn cho `source: "mock"`, `scale.mm_per_px = 40`, `assumed = false` (khớp ảnh xem trước), không trừ hạn mức AI. Mã lạ trả 404.
- **`mock` nhận boolean hoặc chuỗi cũ.** `mock: true` (giao diện gửi) chọn mẫu tự động cho tệp tải lên khi không có khóa AI. Chuỗi `nha-o`, `showroom`, `auto` vẫn được chấp nhận để giữ tương thích test cũ. Giá trị khác bị 422.
- **Xem trước mẫu.** `GET /api/projects/{id}/files/{file_id}/preview` với mã mẫu dựng PNG từ `samples/*.plan.json` ở 40 mm/px, gốc (0,0) mm ở góc trên trái. Vẫn yêu cầu quyền chủ dự án, CSP và nosniff như tệp thật.
- **Lưu phân tích trên máy chủ.** Cột `projects.analysis_json` (migration `0003_analysis_json`, thêm cột nullable). Được ghi khi analyze thành công: `file_id`, `file_name`, `source`, `mm_per_px`, `scale_assumed`, `warnings`, `analyzed_at`. `GET /api/projects/{id}` trả khóa `analysis` (null nếu chưa phân tích).
- **Cảnh báo có id.** Máy chủ gán `w1, w2, ...` khi lưu. `PUT /api/projects/{id}` nhận `analysis: {confirmed_ids: [...], mm_per_px: n}`. Chỉ hai trường này được đổi, id lạ bị 422, và PUT analysis **không tạo phiên bản mặt bằng mới**. Chưa có phân tích thì 422.
- **Xóa tệp tải lên** bỏ `analysis` nếu phân tích dựa trên tệp đó (tệp mẫu thì giữ).
- **Giao diện** không còn dùng localStorage cho phân tích (đã xóa `lib/analysisStore.ts`). Chỉ còn bản sao trong bộ nhớ để phản hồi ngay, lỗi lưu thì hoàn lại và báo tiếng Việt.
- **Nhân bản dự án không sao chép `analysis`**, vì tệp nguồn không được sao chép.
- **Docker.** `.dockerignore` không còn loại nguyên `samples/`. Chỉ `samples/*.plan.json` được đưa vào image (DXF mẫu và `make_samples.py` bị loại). Dockerfile có `COPY samples /app/samples`. `backend/app` (gồm `schemas/` và `config/rules.json`) đã được copy sẵn. Kiểm tra bằng văn bản (`test_deploy_config.py`). **Chưa build image thật (không có Docker).**
- **Máy chủ giả lập** `frontend/dev-mock/server.mjs` đã cập nhật theo cùng hợp đồng để chế độ phát triển không lệch.

Giới hạn đã biết: ảnh nền của mẫu showroom dựng từ mọi tầng nhưng chỉ vẽ tầng 1 (nền hiển thị cho mọi tầng như trước). DXF đọc ra 25 đoạn tường cho mẫu có 10 bức tường: đoạn tường chưa được gộp, số phòng và diện tích khớp (lệch dưới 2,6%).

## 10. Gia cố sau rà bảo mật và QA giai đoạn B

Đợt này sửa các mục rà bảo mật và QA đã ghi nhận ở giai đoạn B. Mỗi mục có test trong `backend/tests/`.

**Đã làm:**

- Quy ước diện tích phòng DXF chuyển sang thông thủy (lòng trong tường). Cạnh vuông góc được đưa về mép trong tường đỡ. Mẫu giữ tâm tường và có ghi chú (mục 8).
- Upload và xử lý file (worker, chuyển DWG) chạy ngoài event loop (threadpool). Ghi file qua tệp tạm rồi đổi tên, dọn sạch khi lỗi bất kỳ.
- Hạn mức AI tính theo số ô thực gửi, trừ trước, hoàn lượt khi lỗi upstream. Có deadline cho cả request, retry tối đa 1 lần, giới hạn đồng thời mỗi người (1) và toàn máy chủ (`AI_MAX_CONCURRENT`).
- Ảnh được giải mã và cắt ô trong worker (tác vụ `image-tiles`), không trong tiến trình API.
- Tiến trình con: môi trường tối thiểu, thư mục tạm, giới hạn bộ nhớ (Job Object trên Windows, RLIMIT_AS trên Linux, cấu hình được), giới hạn số tiến trình, đồng thời `WORKER_MAX_CONCURRENT`, diệt cả cây tiến trình khi hết giờ.
- DWG tắt mặc định ở production (`DWG_CONVERSION_ENABLED`).
- Trình đọc DXF: ngân sách nét, đỉnh, ô lưới và thời gian; lưới không gian cho tường và cửa; đếm thực thể bằng iterator dừng sớm; giới hạn dung lượng 20 MB; chữ ký DXF bắt buộc (không phục hồi file không có chữ ký).
- Kẹp độ tin cậy AI (0,9), mọi phòng AI cần xác nhận, phòng AI không mang loại ngoài trời, làm sạch tên (ký tự điều khiển và bidi), giới hạn số cảnh báo (200).
- `plan.schema.json` có maxItems và maxLength; các giới hạn khớp `app/analysis/limits.py` (test kiểm tra).
- `plan_check` dùng chỉ mục không gian cho tường.
- Độ sâu JSON áp dụng cho mọi body không phải multipart. RecursionError khi đọc JSON của model được bắt.
- Giới hạn giá trị: `value_mm` tối đa 1e6, tỉ lệ mm/px trong [0,001; 1000].
- Cache-Control của xem trước dùng setdefault (giữ `private, max-age=600`).
- Mock kiểm tra số trang PDF. `analyze` vẫn không tự lưu mặt bằng (frontend lưu bằng PUT, xem DATA.md mục 10).

**Chưa làm, và lý do:**

- Cách ly mạng cho tiến trình con: không làm được ở tầng tiến trình. Tiến trình con kế thừa mạng của container. Muốn chặn mạng cần container worker riêng hoặc `network_mode: none`, là thay đổi triển khai, chưa được quyết định.
- Windows không hạ quyền (restricted token, AppContainer), không giới hạn UI/handle. Chỉ có Job Object (bộ nhớ, số tiến trình, diệt cây). Có một khoảng rất ngắn giữa lúc khởi động tiến trình và lúc gán vào Job.
- Linux: hạ quyền chỉ khi chạy bằng root. Container hiện chạy user `elv`, nên bước này không đổi gì. Không có seccomp hay namespace riêng.
- Chưa kiểm chứng nhánh POSIX (RLIMIT, killpg, hạ quyền): máy phát triển là Windows, không có Docker. Nhánh Windows có test thật (Job Object, cây tiến trình, bộ nhớ).
- Chưa thử DWG thật và chưa đo thời gian trên bản vẽ lớn thật (xem mục 8).
- Diện tích DXF: cạnh xiên giữ theo lưới 50 mm (sai số khoảng 25 mm mỗi cạnh). Phòng có lỗ không co cạnh.
- Phân tích AI: một ô lỗi upstream làm cả lần phân tích thất bại (hành vi cũ, giữ nguyên). Không lưu kết quả một phần.
- Hoàn lượt qua nửa đêm UTC: dùng ngày lúc trừ, nên vẫn đúng. Hoàn lượt không có ghi nhật ký riêng, chỉ giảm cột `units` trên dòng `ai_usage`.

## 11. Giai đoạn C: bố trí camera, wifi, rack (thuật toán quy tắc)

Mã nguồn: `backend/app/design/` (geometry, context, cameras, wifi, rack, proposal). Mọi ngưỡng đọc từ `rules.json`. Khóa mới đã thêm (có `source` và `assumed`): `camera.placement.*`, `camera.room_roles.*`, `wifi.assumed_people_per_100m2`, `wifi.path_loss_exponent`, `wifi.coverage_grid_mm`, `wifi.uncovered_warn_pct`, `wifi.closed_room_types`, `wifi.excluded_room_types`, và cho bước bổ sung AP: `wifi.coverage_target_pct`, `wifi.max_ap_per_floor`, `wifi.candidate_grid_mm`, `wifi.min_ap_gap_m`, `wifi.priority_room_types`, `wifi.corridor_room_types` (đều giả định). Mục mới `rack.*` và `defaults.security_level`.

### Hệ tọa độ và hướng

- Hướng 0 độ là trục +y (Bắc), tăng theo chiều kim đồng hồ, cùng quy ước `north_deg` của plan. Góc nhìn camera và hướng rack đều theo quy ước này.
- Camera dome: góc nhìn 100°, tầm dùng để báo phủ là 6 m (giá trị nhỏ nhất của dải nhận diện 6 đến 8 m, để bảo đảm nhận diện). Camera thân: góc nhìn 90°, tầm 30 m (giá trị lớn nhất của dải 6 đến 30 m). Đây là lựa chọn của bộ tính, chưa kiểm chứng với thiết bị thật.

### Ràng buộc cứng: phòng cấm, tường, mặt bằng

- Phòng cấm (phòng ngủ, WC, phòng thay đồ) được kiểm tra theo hai cách, chặn nếu một trong hai trúng: theo `room_id` ghi trên thiết bị, và theo hình học (điểm rơi nằm trong đa giác phòng cấm, biên tính là trong). Hình học luôn được kiểm tra trên tầng của thiết bị, kể cả khi tầng có nhiều phòng.
- Đặt trên hoặc trong tường: khoảng trống đến mép tường (khoảng cách đến đường tâm trừ nửa bề dày) âm. Sát tường (dưới 150 mm) chỉ là cảnh báo. Bộ đặt thiết bị luôn giữ tối thiểu 150 mm.
- Trùng vị trí: hai thiết bị cùng tầng cách dưới 1000 mm là cảnh báo.
- Cùng ràng buộc này áp dụng cho `validate_devices` (API validate) và cho `PUT design` (lỗi thì 422).

### Camera

- Lối vào/ra là cửa đi có phía ngoài là khu ngoài trời hoặc không có phòng, hoặc là cửa chính. Camera dome đặt ở góc phòng phía trong gần cửa nhất, quay vào cửa. Số camera mỗi cửa = `min_per_entrance` của mức an ninh (giả định).
- Cửa chính ra khu ngoài trời có thêm camera thân ngoài trời, đặt cách cửa 1000 mm theo pháp tuyến, quay ra ngoài.
- Hành lang: một camera thân đặt ở đầu hành lang, quay dọc theo chiều dài (thử đầu xa, rồi giữa nếu đầu gần bị chiếm).
- Khu có tài sản (thu ngân, kho, trưng bày): camera thân ở góc xa cửa nhất, quay về cửa (hoặc về tâm phòng nếu không có cửa).
- Phòng khách, bếp, văn phòng, phòng họp, cầu thang: camera dome ở góc phòng, quay chéo vào tâm phòng. Với phòng gần vuông, hướng gần 45°, kiểm tra bằng test.
- Khu ngoài trời người dùng chọn (`outdoor_observe_areas`): camera thân trên biên khu, gần công trình nhất, quay ra ngoài (hướng từ tâm công trình ra). Số camera = `min_per_entrance` của mức an ninh, tối thiểu 1.
- Mật độ (giả định): tổng số camera tối thiểu = diện tích không cấm (m²) × `cameras_per_100m2` / 100 của mức an ninh. Thiếu thì bổ sung camera dome ở các phòng lớn nhất.
- Phần trăm phủ: cửa chính được tính trên các điểm lưới trong bán kính `target_zone_mm` (2 m) phía trong; hành lang tính trên toàn bộ lưới. Quạt nhìn bị tường chắn (đường nhìn cắt đường tâm tường). Dưới 90% thì cảnh báo.
- Mức an ninh: biểu mẫu không có thì mặc định `trung_binh` và ghi assumed. Mức `cao` tăng số camera mỗi cửa lên 2.

### Wifi

- Khu mở (phòng không phải phòng kín, không loại trừ): số AP = max(làm tròn lên diện tích / 100 m², làm tròn lên số người / 25), tối thiểu 1. Đây là các giá trị đầu của dải 100 đến 150 m² và 25 đến 30 người, chọn đầu dải để dày hơn (an toàn hơn).
- Số người: lấy từ `wifi_users` của biểu mẫu. Nếu bỏ trống, ước tính 8 người mỗi 100 m² diện tích có sóng (giả định, ghi assumed). Nhiều tầng: số người chia theo tỉ lệ diện tích khu mở của từng tầng.
- Phòng kín (`phong_hop`, `van_phong`): đúng một AP ở tâm phòng, gắn trần.
- Vị trí khu mở: lấy điểm lưới 500 mm trong các phòng mở, cách tường ít nhất 150 mm, rồi chọn phân bố đều bằng cách lấy điểm xa nhất lặp lại (xấp xỉ khoảng cách 10 đến 15 m giữa các AP khi diện tích lớn). Các AP đặt theo quy tắc này không bị ràng buộc khoảng cách tối thiểu; chỉ AP bổ sung mới theo `min_ap_gap_m`.
- Suy hao qua tường: bán kính hiệu dụng theo hướng = 8 m × 10^(−dB / (10 × 3,5)). Suy hao theo vật liệu lấy từ `wall_attenuation_db` (giả định, chưa đo). Số mũ 3,5 là giả định.
- Bổ sung AP cho vùng chưa phủ (giả định, sau bước khu mở và phòng kín): tính tỉ lệ phủ trên mọi điểm lưới 500 mm của phòng cần sóng (trừ loại trừ). Khi dưới `wifi.coverage_target_pct` = 95% (giả định), thêm AP tham lam: chọn ứng viên trên trần khu mở (lưới `wifi.candidate_grid_mm` = 1000 mm) phủ được nhiều điểm chưa phủ nhất. Dừng khi đạt ngưỡng, hết ứng viên có ích, hoặc chạm `wifi.max_ap_per_floor` = 8 AP mỗi tầng (tổng, kể cả phòng kín). Tất định: hòa thì lấy ứng viên đứng trước theo thứ tự lưới.
- Khoảng cách tối thiểu giữa AP bổ sung: `wifi.min_ap_gap_m` = 5 m (giả định). **Không dùng 10 m của `ap_spacing_m` (brief)** làm ngưỡng cứng: với nhà ở 95 m², mọi ứng viên đều nằm trong 10 m của AP ở giữa nhà nên không thêm được AP nào, và vùng cần sóng vẫn chưa phủ. 10 m vẫn là khoảng cách khuyến nghị cho khu lớn; ngưỡng 5 m cần xác nhận khi triển khai thật.
- Ưu tiên phòng ngủ: khi còn điểm phòng ngủ (`wifi.priority_room_types`) chưa phủ, chọn trước ứng viên trên hành lang (`wifi.corridor_room_types`) nếu có ứng viên hợp lệ phủ được điểm phòng ngủ. Không có thì chọn ứng viên chung. Lý do AP bổ sung ghi: "Bổ sung để phủ phòng X vì tường làm giảm tín hiệu."
- Phòng kín không nhận AP bổ sung: mỗi phòng kín vẫn đúng một AP.
- Vùng còn chưa phủ sau các bước trên: nếu quá `wifi.uncovered_warn_pct` = 10% điểm kiểm tra của tầng, báo `wifi_chua_phu`. Cảnh báo này là kết quả thật, không phải lỗi: thường gặp khi tường gạch và bê tông (suy hao lớn) cùng khoảng cách tối thiểu chặn các góc phòng nhỏ cạnh AP đã đặt.
- Hệ quả quan trọng: số AP bổ sung phụ thuộc trực tiếp vào các suy hao tường (giả định, chưa đo). Với suy hao này, nhà ở 95 m² cần 5 AP (tổng) để đạt 95%. Nếu thực tế suy hao nhỏ hơn, số AP sẽ ít hơn. Cần đo tín hiệu thực tế hoặc xác nhận lại số liệu trước khi báo giá.
- Loại trừ khỏi wifi: WC, kỹ thuật, ngoài trời, cống (`excluded_room_types`).

### Rack

- Nếu người dùng chỉ định phòng (`rack_location.room_id`) thì dùng vị trí đó (điểm `position_mm` nếu nằm trong phòng, không thì tâm phòng). Lý do ghi "Người dùng chỉ định".
- Nếu không: ứng viên là điểm lưới 500 mm trong các phòng ưu tiên (kho, kỹ thuật, cầu thang) và các ô `rack_candidates` của mặt bằng nằm trong các phòng này. Không có phòng ưu tiên thì dùng mọi phòng trong nhà, trừ phòng cấm.
- Chi phí: tổng chiều dài Manhattan tới mọi camera và AP. Giữa hai tầng: nếu có trục đứng (`risers`) nối cả hai tầng thì cáp đi qua trục (chọn trục tốt nhất), không có thì đi thẳng; cộng chênh cao sàn.
- Chọn tầng: mặc định tầng thấp nhất. Chỉ chọn tầng khác khi tiết kiệm dây hơn `floor_tolerance_pct` (10%) so với tầng thấp nhất. Lý do ghi rõ tầng và tổng chiều dài.
- Giả định: chiều dài dây là ước lượng (không tính đường đi thực tế trong tường, không tính dự phòng). Dùng để chọn vị trí, chưa phải số đo thi công.

### Tất định và trạng thái

- Không dùng ngẫu nhiên, không dùng thời gian. Thứ tự duyệt phòng, tầng, cửa và lưới đều cố định. Test kiểm tra hai lần dựng cho cùng kết quả.
- Đề xuất là đọc thuần: không tạo phiên bản dự án mới. Chỉ `PUT design` lưu.
- Mọi thiết bị đề xuất có `assumed: true` và `locked: false` cho tới khi người dùng khóa.
- Mẫu chạy được: `samples/nha-o-1-tang` và `samples/showroom-2-tang`. Kết quả hiện tại: nhà ở 8 camera, 1 AP, rack ở kho; showroom 17 camera, 7 AP, rack ở cầu thang tầng 1 (xem PROGRESS.md).


## 12. Giai đoạn D: đi cáp, đóng thùng, TIA-568, vật tư (thuật toán quy tắc)

Mã nguồn: `backend/app/cabling/`. Khóa mới trong `rules.json` (có `source` và `assumed`): `cable.device_drop_mm` (brief), `cable.cat6_outer_diameter_mm`, `cable.lane_spacing_mm`, `cable.route_penalty_mm`, `cable.label_box_mm`, `tia.warning_length_m` (brief), `tia.patch_cord_each_end_m`, `tia.conduit_sizes_mm`, `tia.tray_sizes_mm`, `rack.default_height_mm`, `rack.cabinet_sizes_u`, `nvr.multi_unit_channels`, `storage.disk_sizes_tb`, `storage.max_bays`, `poe.spare_pct` (brief), `materials.switch_port_steps` (brief), `materials.patch_cords_per_run`, `materials.corrugated_per_outdoor_cam_m`, `materials.junction_box_every_m`, `materials.rack_units`.

### Đồ thị trục trên trần (graph.py)

- Mỗi tầng là một đồ thị theo lưới Hanan: đường kẻ ngang và dọc qua đỉnh phòng, tâm cửa, tâm phòng, tâm trục đứng và cầu thang, vị trí rack và thiết bị. Nút là giao điểm nằm trong phòng. Cạnh nối hai nút liền kề trên cùng đường kẻ, chỉ khi đoạn đó nằm trong mặt bằng. Mọi cạnh vuông góc (Manhattan).
- Trục chính (hành lang, khu thông) không chỉ định trước. Nó hình thành từ Dijkstra: đường qua cửa đi không bị phạt nên cáp tự chạy qua hành lang và các cửa.
- Xuyên tường không qua cửa đi bị phạt 3000 mm (`cable.route_penalty_mm.wall`) khi chọn đường. Phạt không cộng vào chiều dài. Cáp xuyên tường chỗ khác cửa là giả định phải khoan lỗ, cần xác nhận tại hiện trường. Đi qua hộp tên phòng bị phạt 1500 mm để tránh đè chữ.
- Nhiều tầng: trục đứng (`risers`) và cầu thang (`stairs`) nối các tầng, chi phí cạnh = chênh cao độ sàn. Rack ở tầng của nó.
  - Trục đứng: cùng `id` có thể khai báo ở nhiều tầng, MỖI TẦNG một vị trí riêng. Cần vì các mặt bằng thường vẽ cạnh nhau trên một bản vẽ nên tọa độ mỗi tầng lệch nhau (VinFast lệch 42 m). Tầng không khai báo riêng dùng cùng tọa độ với tầng khai báo đầu tiên (cách cũ, khai báo một lần). Áp dụng cả cho ước lượng chiều dài khi chọn rack (`design/rack.py`). Cầu thang vẫn nối cùng tọa độ, chưa hỗ trợ tầng lệch.
- Thiếu trục đứng: nhiều tầng mà tầng có thiết bị không nối được tới tầng đặt rack (không `risers`, không `stairs` nối) thì `compute_cabling` giả định một trục đứng cho mỗi tầng đó, đặt cùng vị trí TƯƠNG ĐỐI (so với góc dưới-trái mặt bằng) với rack, kéo vào phòng gần nhất nếu rơi ngoài phòng. Chỉ trong tính toán (không ghi vào mặt bằng), có cảnh báo `gia_dinh_truc_dung` và mục trong `assumptions`, cần xác nhận. Cầu thang hoặc trục đứng thật, khi có, luôn được dùng thay cho giả định.
- Thiết bị không có đường tới rack: thông báo nêu lý do cụ thể (thiết bị hoặc rack nằm ngoài mọi phòng, hoặc phòng không thông tới phòng rack qua cửa hay khe tường tối đa 600 mm).
- Phòng được dựng đến mép trong tường nên hai phòng kề nhau cách nhau đúng bề dày tường. Dây được nối qua: (1) cầu qua cửa đi: từ tâm cửa tìm phòng ở bốn hướng trong 1,5 m (chỉ khi tâm cửa nằm ngoài mọi phòng), không phạt tường; (2) khoan xuyên khe tường tối đa 600 mm giữa hai phòng, bị phạt như cắt tường không có cửa. Khoảng trống lớn hơn 600 mm không được nối (giả định, `graph.py`: `WALL_GAP_MAX_MM`, `DOOR_PROBE_REACH_MM`).
- Hình sao: mỗi thiết bị một đường Dijkstra riêng từ rack, không nối tiếp giữa các thiết bị.
- Thiết bị không đến được (ngoài mặt bằng hoặc không có lối thông): tuyến báo `khong_co_duong`, không tính chiều dài.
- Giả định: cáp không đi trong bề dày tường, không đi dọc đường tâm tường (coi như không cắt). Trần thông suốt giữa các phòng cùng tầng.

### Tuyến và làn (routes.py)

- Polyline vuông góc. Các tuyến chung một cạnh được tách làn cách 150 mm (`cable.lane_spacing_mm`, giả định). Tuyến rẽ trái ở làn trái, rẽ phải ở làn phải, đi thẳng ở giữa. Tại điểm đổi làn có một đoạn nhảy vuông góc, vẫn là Manhattan.
- Thuật toán làn (đợt giảm giao cắt): các tuyến từ rack hợp thành một cây, làn trên mỗi đoạn xếp theo thứ tự DFS của cây. Khóa so sánh là chuỗi mã rẽ từ rack tới đích: rẽ trái 0, đi thẳng và đổi tầng 1, rẽ phải 2, bước đầu theo hướng tuyệt đối. Tuyến rẽ trái nằm bên trái, nên tuyến rẽ về sau cùng hướng không còn bị xếp tùy id. Làn đi thẳng sau khi tách giữ nguyên làn (xem dưới).
- Giả định mới (đợt này, cần xác nhận khi thi công):
  - Co khoảng cách làn: bó nhiều tuyến có khoảng cách làn `min(150 mm, 2 x (đoạn ngắn nhất kề bó) / 2 / (n-1))`. Lý do: tại góc, điểm rẽ là giao của hai đường lệch làn. Đoạn kề ngắn hơn làn thì điểm góc bị đẩy lùi và polyline quay ngược (đã thấy ở đoạn rack dài 100 mm). Co lại không đổi thứ tự làn.
  - Bó một tuyến giữ làn của đoạn trước (không nhảy về tâm khi đi thẳng), trừ đoạn cuối của tuyến, luôn về tâm thiết bị. Tránh một đoạn nhảy ngang cắt các tuyến rẽ tại nút đó.
  - Đoạn đứng (đổi tầng) không chiếm làn và được xếp như đi thẳng.
  - Định tuyến quanh nhãn: hộp nhãn được nới thêm 150 mm mỗi phía khi chọn đường (`ROUTE_LABEL_MARGIN_MM`). Đếm đè nhãn vẫn dùng hộp gốc.
- Kết quả đo (chuẩn trước: nhà ở 44, showroom 193 giao cắt):
  - Nhà ở: 8 giao cắt (giảm 82%), đè nhãn 3 lần trên 3 tuyến (chuẩn 5 lần trên 4 tuyến), tổng 192,8 m (chuẩn 189,8, tăng 1,6%), tuyến dài nhất 22,2 m.
  - Showroom: 50 giao cắt (giảm 74%), đè nhãn 3 lần trên 3 tuyến (chuẩn 3 trên 3), tổng 526,3 m (chuẩn 568,1, giảm 7,4%), tuyến dài nhất 28,6 m.
  - Mục tiêu đặt ra: giảm ít nhất 70% trên cả hai mẫu, không tăng tổng quá 5%, không tăng đè nhãn. Đạt cả ba. Ngưỡng hồi quy: nhà ở không quá 10, showroom không quá 55 (`test_cabling_crossings.py`).
- Giao cắt còn lại (8 và 50) CHƯA chứng minh là bất khả tránh. Chưa có thuật toán phẳng đảm bảo bằng 0. Phần lớn nằm gần rack. Chưa làm: nhiều cổng vào rack, tie-break Dijkstra theo số giao cắt.
- Đè nhãn: hộp tên phòng rộng theo số ký tự (200 mm mỗi ký tự, cao 300 mm, rộng tối thiểu 1000 mm, giả định). Tuyến đè lên hộp được báo theo tên phòng. Hộp mã thiết bị chưa tính.
- Màu: camera đỏ, wifi (AP) xanh.

### Công thức chiều dài (lengths.py)

- ngang = tổng độ dài polyline (mm, đo trên bản vẽ).
- lên/xuống = trần tới thiết bị (`cable.device_drop_mm`: dome và AP 300 mm, camera thân 600 mm, số này từ brief) + max(0, trần − cao rack) + chênh cao tầng khi cáp qua tầng khác.
- Cao trần: `form_inputs.ceiling_height_mm` nếu có, không thì `project.ceiling_height_mm` của mặt bằng. Cao rack mặc định 1800 mm (`rack.default_height_mm`, giả định).
- dự phòng = 3000 mm tại rack + 500 mm tại thiết bị (brief, khớp `cable.rack_slack_mm` và `device_slack_mm`).
- TỔNG = (ngang + lên/xuống + dự phòng) × 1,10, làm tròn lên 0,1 m. Hao hụt áp lên tổng, không áp lên từng phần.
- Lưu ý: `cable.vertical_slack_mm` trong rules ghi là "dự phòng lên/xuống", nhưng bộ tính dùng khoảng trần tới thiết bị theo brief. Bộ tính dùng khóa mới `device_drop_mm` để tách bạch, khóa cũ giữ nguyên. Cần chốt lại cách đọc.
- Kiểm tay: ngang 20 m, dome, trần 3,0 m, rack 1,8 m: lên/xuống 1,5 m, dự phòng 3,5 m, tổng (20 + 1,5 + 3,5) × 1,1 = 27,5 m. Camera thân: lên/xuống 1,8 m, tổng 27,9 m. Có trong `test_cabling_lengths.py`.

### TIA-568, ống và máng (tia.py)

- Kênh ngang tối đa 90 m (TIA-568, `tia.max_channel_m`). Kiểm tra trên TỔNG có hao hụt (bảo thủ). Trên 90 m là đỏ. Từ 80 m là vàng (`tia.warning_length_m`, brief).
- Permanent link ước tính = tổng tuyến. Channel ước tính = tổng + 2 dây nhảy 5 m (`tia.patch_cord_each_end_m`, giả định).
- Cáp mạng cách cáp điện tối thiểu 200 mm (`tia.power_separation_mm`, brief). Mặt bằng hiện tại không có dữ liệu cáp điện, nên ghi "chưa kiểm tra được, cần hiện trường". Hàm kiểm tra đã sẵn sàng (`power_clearance`) nếu sau này có dữ liệu cáp điện. Hướng dẫn thi công ghi khoảng cách 200 mm.
- Ống luồn: D16, D20, D25 với lòng trong 12,5, 16,0, 20,0 mm (giả định, cần đối chiếu catalogue). Cáp Cat6 đường kính ngoài 6,0 mm (giả định). Lấp đầy = n × (d/D)² ≤ 40% (`tia.conduit_fill_pct`, brief). Chọn cỡ nhỏ nhất đạt, tính theo số cáp chung trên từng đoạn trục chính.
- Máng cáp: khi không ống nào đạt (đoạn trục dày), dùng máng 100×50, 200×50, 300×50, 400×50 mm (giả định). Lấp đầy ≤ 50% (`tia.tray_fill_pct`, brief). Không cỡ nào đạt thì lỗi `thieu_ong_mang` gắn với đoạn trục.
- Tham chiếu: TIA-568 cho kênh 90 m, TIA-569 cho ống và máng. TCVN 9208:2012 áp dụng cho công trình CÔNG NGHIỆP. Nhà ở và công cộng dùng TCVN 9207:2012. Chưa xác minh điều khoản TCVN cụ thể nào; tài liệu này không khẳng định điều khoản TCVN nào.

### Đóng thùng (bins.py)

- Thùng 305 m (`cable.bin_length_m`, brief). Sắp tuyến giảm dần theo tổng, first-fit, mỗi tuyến đúng một thùng, không nối cáp giữa các tuyến. Tuyến dài hơn 305 m: lỗi `thung_qua_dai` gắn với tuyến, tuyến đó không được xếp thùng.

### Vật tư (bom.py)

- NVR: camera × (1 + 20%), làm tròn lên bậc 4/8/16/32 kênh (`nvr.channel_steps`, brief). Trên 32 kênh: nhiều đầu NVR 32 kênh (`nvr.multi_unit_channels`, giả định). Không dùng cấu hình 64 kênh.
- Ổ cứng: camera × 4 Mbps × 86400 s × số ngày / 8 / 1e6 = TB thập phân. Đổi sang TiB × 0,9095. Chọn dung lượng ổ thương mại (`storage.disk_sizes_tb`, giả định) cho tổng dung lượng thô nhỏ nhất với số ổ không quá số khay (`storage.max_bays` = 8, giả định). Có thể gồm nhiều ổ dung lượng nhỏ, cần cân nhắc khi báo giá.
- PoE: tổng W theo loại thiết bị (`poe.watts_per_device`, giả định) × 1,2 (`poe.spare_pct`, brief). Switch: (thiết bị + 1 uplink) × 1,2, làm tròn lên cỡ 8/16/24/48 (`materials.switch_port_steps`, brief). Không kiểm tra công suất từng switch so với `poe.switch_budget_pct` (giả định 80%).
- Tủ rack: U = NVR × 2 + switch × 1 + patch panel × 1 (mỗi 24 cổng) + nguồn 1 + dự phòng 2 (`materials.rack_units`, giả định). Chọn cỡ 6, 9, 12, 15, 18, 22, 27, 42U nhỏ nhất đủ.
- RJ45: tuyến × 2 × 1,2, làm tròn lên (brief). Dây nhảy: tuyến × 1 (`materials.patch_cords_per_run`, giả định, phía rack).
- Ống PVC cây 2,9 m: (đi ống × 1,1) / 2,9, làm tròn lên (brief). "Đi ống" = đoạn trục đi ống cộng đoạn đứng rack và thiết bị. Kẹp mỗi 0,8 m (brief). Hộp nối mỗi 30 m (`materials.junction_box_every_m`, giả định). Ruột gà 5 m mỗi camera ngoài trời (`materials.corrugated_per_outdoor_cam_m`, giả định). Camera ngoài trời là camera đặt trong phòng loại `cong_san` hoặc `ngoai_troi`.

### Tất định và trạng thái

- Không ngẫu nhiên. Thứ tự tuyến theo thứ tự thiết bị, đoạn theo mã. Cùng đầu vào cho cùng kết quả.
- POST không ghi gì. PUT là bước lưu, theo `design.schema.json`.
- Sửa tay (`overrides`) thay thế ba thành phần chiều dài, tính lại tổng, thùng và vật tư, đánh dấu `manual_fields`. Polyline không đổi.
- Chưa kiểm chứng: đường kính ống, máng, cáp, công suất PoE, dung lượng ổ, hao hụt thi công. Đều là giả định trong rules.

## 13. Giai đoạn E: xuất DXF, Excel, PDF

Chi tiết hợp đồng và layer: DATA.md mục 13. Font và nguồn: ASSETS.md.

### Tổng quát
- Xuất không tốn lượt AI, không ghi vào dự án. Mọi số liệu lấy từ `compute_cabling` gọi lại mỗi lần xuất. Đã kiểm trên hai mẫu: tổng cáp, tuyến dài nhất và số thùng khớp giữa API cabling và file Excel/PDF.
- Thiếu mặt bằng, thiết bị hoặc rack thì khóa xuất với 409 tiếng Việt. Mặt bằng không có phòng nào coi như chưa có mặt bằng.
- Chỉ chủ dự án và admin xuất được (người khác 404), như các API khác.
- File tạm trong `DATA_DIR/exports`, dọn theo `RETENTION_DAYS` khi có lượt xuất mới. Tác vụ bảo trì định kỳ (`services/maintenance.py`) chưa gọi dọn thư mục này (ngoài phạm vi đợt này), nên file quá hạn có thể còn đến lượt xuất kế tiếp.
- Tên tải về có dấu, gửi bằng `filename*=UTF-8''` kèm tên ASCII dự phòng (bỏ dấu, thay ký tự lạ bằng `_`).

### DXF
- Phiên bản R2010 (AC1024), đơn vị mm, `$INSUNITS = 4`. Giả định: tọa độ là mm thật, bản vẽ 1:1, tỉ lệ in do người dùng chọn khi in (khung tên ghi "xem bản PDF").
- Mã hóa UTF-8. AutoCAD đọc UTF-8 cho R2007 trở lên (`$DWGCODEPAGE` không dùng). Kiểm bằng đọc lại `ezdxf`, chưa mở bằng AutoCAD thật.
- Kiểu chữ `ELV_VN` dùng font `arial.ttf`. Máy không có Arial thì AutoCAD thay font; tiếng Việt vẫn đọc được nhờ UTF-8.
- Tên layer có dấu cách (`ELV-CAP CAMERA`) theo yêu cầu gốc. Rủi ro: một số công cụ CAD cắt khoảng trắng trong tên layer. Tùy chọn `layer_style=underscore` cho `ELV-CAP_CAMERA`. Chưa biết AutoCAD có chấp nhận dấu cách không. Cần mở thử bằng AutoCAD thật.
- Ký hiệu thiết bị là block (`ELV_DOME`, `ELV_BODY`, `ELV_AP`, `ELV_RACK`), xoay theo `direction_deg` (0 = +y theo chiều kim đồng hồ, đổi sang góc CCW của DXF).
- Vùng nhìn camera: quạt 24 cạnh, cắt theo tường bằng `view_polygon` (cùng thuật toán với bố trí). Nét đứt (`DASHED`).
- Vùng phủ AP: vòng tròn bán kính `coverage.radius_mm`, độ trong suốt 75% (vòng mờ).
- Tuyến cáp: LWPOLYLINE tách theo tầng (một tuyến nhiều tầng thành nhiều polyline). Nhãn tuyến: `<mã thiết bị>: <tổng m> m`, dấu phẩy thập phân.
- Nhiều tầng: tầng sau dịch sang phải, khoảng cách 3000 mm (`FLOOR_GAP_MM`). Tên tầng viết hoa phía trên mặt bằng. Tên rack ghi kèm tầng.
- Hướng Bắc: mũi tên theo `project.north_deg`, đặt phía trái bản vẽ.

### Excel
- Công thức trong ô, hàm và dấu phân tách tiếng Anh (openpyxl). Cột J là `=(F+G+H)*(1+I)` theo brief, cột I là hao hụt dạng phần trăm (0,10). Cột K làm tròn lên 0,1 m để khớp TIA của app (`ROUNDUP(ROUND(J,6),1)`). Giả định: TIA và tổng cả file dùng cột K.
- Dự phòng 3 m tại rack và 0,5 m tại thiết bị: cột H là tổng dự phòng (3,5 m mỗi tuyến).
- Hao hụt 10% áp lên tổng ba thành phần (cột I cho từng tuyến), không áp lên từng phần.
- Dung lượng ghi hình: công thức `camera x Mbps x 86400 x ngày / 8 / 1000000` (TB thập phân, 1 TB = 10^12 byte), TiB = TB x 0,9095. Số ổ, switch, NVR, tủ rack lấy từ kết quả app, không tính lại trong Excel.
- Cột "Thùng" và "Trạng thái TIA" chỉ để tham khảo, không có công thức.
- File không có giá trị tính sẵn (openpyxl không ghi giá trị cache). Excel và LibreOffice tính khi mở. Trình xem không tính công thức sẽ hiện ô trống.
- Không có Excel hay LibreOffice trên máy kiểm thử. Công thức được kiểm bằng bộ đánh giá nhỏ trong `tests/xlsx_formula_eval.py` (chỉ tập hàm đang dùng), so với số app tính. Chưa tính lại bằng Excel thật.

### PDF
- A3 ngang (1190,55 x 841,89 pt). Đơn vị bản vẽ mm. Tỉ lệ in tự chọn: mẫu số nhỏ nhất trong {50, 100, 200, 500, 1000, 2000, 5000} để mặt bằng (kèm lề) vừa khung, ghi vào khung tên. Mặt bằng mẫu nhà một tầng ra 1:100 (khung bao gồm sân ngoài).
- Mỗi tầng một trang mặt bằng vector. Bảng số liệu sau đó tự chia trang. Nhà một tầng: 2 trang (giới hạn của brief). Showroom 2 tầng: 4 trang.
- Vùng phủ và vùng nhìn bị cắt trong khung mặt bằng. Vùng nhìn ngoài nhà vượt khỏi tường nên kéo dài, đó là hệ quả của thuật toán bố trí (không có tường ngoài trời), không phải lỗi xuất.
- Khung tên: dự án, địa chỉ (từ `plan.project.address`, không có thì ghi "(chưa có)"), người lập = tên đầy đủ của người xuất, ngày lập (ngày xuất trên máy chủ), tầng, tỉ lệ, số tờ `Tờ i/N`, đơn vị.
- Ghi chú và giả định trong trang bảng: giả định từ cabling, giả định vật tư (`rules.json`), TCVN 9207:2012 (nhà ở, công cộng) và TCVN 9208:2012 (công nghiệp). Chưa xác minh điều khoản TCVN nào. Mặt bằng mẫu được ghi chú là mô phỏng.
- Font DejaVu Sans nhúng dạng subset (ASSETS.md). Không dùng font Windows.
- Không thêm thư viện mới: reportlab, openpyxl, ezdxf, pypdfium2 đã có trong `requirements.txt`. `pyflakes` chỉ dùng để kiểm lint trong môi trường phát triển, không thêm vào requirements.
