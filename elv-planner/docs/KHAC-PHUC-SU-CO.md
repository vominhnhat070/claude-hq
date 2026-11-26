# Khắc phục sự cố ELV Planner

Tài liệu này tra theo **triệu chứng**. Mỗi bảng có ba cột: triệu chứng (thông báo hoặc hiện tượng bạn thấy), nguyên nhân thường gặp, và cách xử lý. Thông báo trích nguyên văn từ hệ thống khi có thể.

Quy ước: lệnh `docker compose` chạy trong thư mục `elv-planner` trên máy chủ. Thay `elv.congty.local` bằng `DOMAIN` của bạn.

Trước khi tra bảng, làm ba việc sau:

1. `docker compose ps`: container nào không `healthy`?
2. `curl -sk https://elv.congty.local/api/health`: kết quả là gì?
3. `docker compose logs --tail=100 app`: có dòng lỗi nào không?

---

## 1. Không vào được trang

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Trình duyệt báo "không tìm thấy máy chủ" hoặc `ERR_NAME_NOT_RESOLVED` | Máy người dùng không phân giải được `DOMAIN`. Chưa thêm bản ghi DNS hoặc file hosts. | Làm lại DEPLOY.md mục 8. Trên máy người dùng chạy `ping elv.congty.local` (thay tên thật). Phải ra đúng IP máy chủ. |
| Trang không mở, quay mãi rồi báo hết thời gian | Container đã dừng, hoặc tường lửa chặn cổng 443. | `docker compose ps`. Nếu `caddy` không chạy, `docker compose start caddy`. Kiểm tra tường lửa cho cổng 80 và 443 trong mạng nội bộ. |
| Trình duyệt báo "Kết nối không phải riêng tư" hoặc "chứng chỉ không đáng tin" | Chưa cài `root.crt` của CA nội bộ trên máy này. Với Firefox, phải cài trong Firefox. Hoặc đang vào bằng IP, trong khi chứng chỉ cấp cho tên miền. | Cài `root.crt` theo DEPLOY.md mục 9. Luôn vào bằng `DOMAIN`, không vào bằng IP. |
| Trang trắng, hoặc báo "Giao diện chưa được build" (503) | Chạy backend trên máy phát triển mà chưa có thư mục `frontend/dist`. Trong Docker không xảy ra, vì `Dockerfile` tự build giao diện. | Chạy `npm ci` và `npm run build` trong `frontend/`, rồi khởi động lại backend. Trong Docker, nếu gặp lỗi này, chạy `docker compose up -d --build` và xem log build. |
| Sau khi cập nhật, trang hiện giao diện cũ hoặc lỗi lạ | Trình duyệt giữ bản cũ trong bộ nhớ đệm. | Nhấn Ctrl+F5 (hoặc Cmd+Shift+R trên Mac). Nếu vẫn lỗi, xóa dữ liệu trang của `DOMAIN` trong cài đặt trình duyệt. |
| Vào được `/api/health` nhưng trang chính báo lỗi | Thường do giao diện bị lưu bản cũ trong trình duyệt, hoặc image chưa được build lại sau cập nhật. | Nhấn Ctrl+F5. Nếu vẫn lỗi, build lại: `docker compose up -d --build`. |
| Vào bằng IP (ví dụ `https://10.0.0.5`) báo `403` "Yêu cầu bị từ chối vì nguồn không được phép." | Hệ thống chỉ chấp nhận nguồn là `DOMAIN` (cộng `CORS_ORIGINS`). | Vào bằng `DOMAIN`. Không nên dùng IP. Nếu bắt buộc, thêm `https://10.0.0.5` vào `CORS_ORIGINS` trong `.env`, rồi `docker compose up -d`. |

---

## 2. Đăng nhập và tài khoản

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| "Tên đăng nhập hoặc mật khẩu không đúng." (401) | Gõ sai tên hoặc mật khẩu. Hệ thống không nói tên nào sai, để không lộ tài khoản. | Kiểm tra lại (chữ hoa, chữ thường đều được với tên đăng nhập, mật khẩu phân biệt hoa thường). Nhờ quản trị viên đặt lại mật khẩu nếu cần. |
| "Đăng nhập thất bại quá nhiều lần. Vui lòng thử lại sau N phút." (429) | Đã sai 5 lần với một tài khoản từ một máy trong 15 phút. | Chờ hết số phút ghi trong thông báo. Không thử lại trong thời gian này, vì mỗi lần thử sai đều làm kéo dài khóa. |
| "Tài khoản tạm khóa do đăng nhập sai quá nhiều lần. Vui lòng thử lại sau N phút." (429) | Đã có 20 lần sai với tài khoản này trong 60 phút, từ mọi máy. Có thể có người cố tình thử. | Chờ hết thời gian. Không có nút mở khóa tạm. Nếu nghi có người tấn công, báo quản trị viên và xem log. |
| "Quá nhiều yêu cầu" hoặc "Bạn gửi quá nhiều yêu cầu. Vui lòng thử lại sau ít phút." (429) khi đăng nhập | Giới hạn 10 lần đăng nhập mỗi phút cho mỗi IP. Nhiều người dùng chung một IP (Docker Desktop trên Windows, NAT) sẽ dùng chung giới hạn này. | Chờ một phút. Nếu nhiều người gặp cùng lúc, nguyên nhân thường là NAT. Xem DEPLOY.md mục 2b và mục 14. |
| Quên mật khẩu quản trị viên (và không còn quản trị viên nào khác) | Hệ thống không có lệnh đặt lại mật khẩu từ dòng lệnh. Lệnh `create_admin` chỉ tạo tài khoản mới, và từ chối tên đã có. | Tạo một quản trị viên mới bằng tên khác: `docker compose exec -it app python -m app.create_admin --username admin2`. Đăng nhập bằng tài khoản mới, vào **Quản trị người dùng**, bấm **Đặt lại mật khẩu** cho tài khoản cũ. Trước khi làm, sao lưu (xem `docs/SAO-LUU-KHOI-PHUC.md`). **Không sửa CSDL bằng tay.** |
| Quên mật khẩu, nhưng vẫn còn quản trị viên khác | Bình thường. | Quản trị viên khác vào **Quản trị người dùng**, bấm **Đặt lại mật khẩu**, gửi mật khẩu mới qua kênh an toàn. |
| "Tài khoản đã bị khóa" hoặc không đăng nhập được dù đúng mật khẩu | Quản trị viên đã khóa tài khoản (`is_active` = tắt). Hoặc đang bị khóa tạm (mục trên). | Nhờ quản trị viên mở khóa trong **Quản trị người dùng**. Nếu là khóa tạm, chờ hết thời gian. |
| "Vui lòng đăng nhập để tiếp tục." (401) khi đang làm việc | Phiên đã hết (mặc định 12 giờ), hoặc quản trị viên vừa khóa, đổi vai trò, đặt lại mật khẩu, hoặc bạn đã đăng xuất ở thiết bị khác. | Đăng nhập lại. Nếu bạn không đăng xuất mà vẫn gặp lỗi này thường xuyên, báo quản trị viên. |
| Sau khi nâng cấp, mọi người phải đăng nhập lại | Bình thường. Nâng cấp lên migration `0002` làm mọi phiên cũ hết hiệu lực. | Thông báo người dùng trước khi nâng cấp. Xem DEPLOY.md mục 16. |
| "Phiên làm việc không hợp lệ. Hãy tải lại trang và thử lại." (403) | Cookie chống giả mạo (`csrf_token`) bị mất hoặc không khớp. Thường do trình duyệt chặn cookie, hoặc trang cũ còn mở sau khi đăng nhập lại. | Tải lại trang (F5). Nếu vẫn lỗi, xóa cookie của `DOMAIN` rồi đăng nhập lại. Kiểm tra trình duyệt không chặn cookie của trang nội bộ. |
| "Chỉ quản trị viên mới được thực hiện thao tác này." (403) | Tài khoản không có vai trò quản trị. | Nhờ quản trị viên đổi vai trò, nếu đúng là cần quyền này. |
| Không thấy dự án của đồng nghiệp, hoặc mở link dự án báo "Không mở được dự án này" | Người dùng thường chỉ thấy dự án của mình. Với người khác, hệ thống trả lỗi như không tồn tại. | Đây là thiết kế. Nhờ quản trị viên xem, hoặc nhờ chủ dự án nhân bản. |
| Admin không tự khóa được chính mình, hoặc không tự hạ quyền | Quy tắc an toàn: quản trị viên không thể tự khóa hoặc tự hạ quyền. (400) | Nhờ một quản trị viên khác làm. |
| Tạo tài khoản báo "Tên đăng nhập đã tồn tại." | Tên đã có trong hệ thống. | Chọn tên khác. |
| Tạo tài khoản báo "Tên đăng nhập cần 3 đến 64 ký tự, chỉ gồm chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang." | Tên có dấu hoặc ký tự khác. | Dùng tên không dấu, ví dụ `nguyen.van.a`. |
| Tạo tài khoản báo mật khẩu quá ngắn | Mật khẩu dưới 10 ký tự. | Đặt mật khẩu tối thiểu 10 ký tự. |

---

## 3. Tải bản vẽ

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| "Định dạng tệp chưa được hỗ trợ. Chọn tệp DXF, DWG, PDF, JPG hoặc PNG." | Đuôi file khác (ví dụ `.rvt`, `.pln`, `.docx`). | Xuất sang DXF từ phần mềm CAD, hoặc xuất PDF, hoặc ảnh. |
| "Nội dung file không khớp với đuôi .dxf. File có thể bị đổi tên hoặc hỏng." (422) | Đổi tên đuôi file, hoặc file bị hỏng khi lưu. | Xuất lại từ phần mềm gốc. Không đổi tên đuôi thủ công. |
| DXF bị từ chối dù đúng đuôi | File DXF nhị phân (không phải ASCII). Hệ thống không đọc DXF nhị phân. | Trong AutoCAD, khi **Save As**, chọn **DXF ASCII**. |
| "Tệp quá lớn. Giới hạn là 25 MB." (413) | Vượt giới hạn tải lên. | Xóa layer thừa, xóa bản vẽ nền ảnh (raster) không cần, hoặc xuất lại với ít chi tiết hơn. Người phụ trách máy chủ có thể tăng `UPLOAD_MAX_MB`, nhưng phải tăng cả `request_body` trong `deploy/Caddyfile` (đang 30 MB). |
| "File DXF quá lớn. Giới hạn là 20 MB." (413) | Vượt `DXF_MAX_MB`. | Như trên. Người phụ trách máy chủ có thể tăng `DXF_MAX_MB` (tối đa 200). |
| "File DXF quá phức tạp" hoặc "Xử lý file quá lâu (vượt 60 giây). File có thể quá phức tạp, hãy thử file nhỏ hơn." (422) | Quá nhiều thực thể (mặc định tối đa 200 000), hoặc xử lý quá thời gian. | Xóa layer và đối tượng không cần thiết (ảnh, khối trang trí). Chia bản vẽ theo tầng. Người phụ trách máy chủ có thể tăng `WORKER_TIMEOUT_S` (tối đa 600). |
| "Máy chủ đang xử lý nhiều file cùng lúc. Thử lại sau ít phút." (429) | Đã đạt giới hạn `WORKER_MAX_CONCURRENT` (mặc định 2) trên cả máy chủ. | Chờ vài phút rồi thử lại. |
| "Không xử lý được file này. File có thể bị hỏng." (422) | File DXF lỗi cấu trúc, hoặc thiếu phần HEADER. | Mở file trong phần mềm CAD để kiểm tra. Xuất lại DXF. |
| "Không tìm thấy phòng nào trong bản vẽ" (422) | Không có nhãn chữ nào nhận diện được loại phòng, hoặc không có tường khép kín. | Đặt nhãn phòng bằng chữ (ví dụ "Phòng ngủ", "WC", "Bếp"). Khép tường quanh phòng. |
| "Không dựng được mặt bằng hợp lệ từ file này. Hãy thử file rõ hơn." (422) | Kết quả đọc không đạt kiểm tra cấu trúc. | Thử file rõ hơn, hoặc xuất lại. |
| DWG: "Chưa có công cụ chuyển file DWG. Hãy làm một trong hai cách: ..." (422) | Image Docker không có công cụ chuyển DWG (ODA File Converter hoặc LibreDWG). | Trong AutoCAD, chọn **Save As** và định dạng **DXF**, rồi tải file DXF lên. Đây là cách khuyến nghị. |
| DWG: "Máy chủ này chưa bật chuyển file DWG. Hãy xuất bản vẽ sang DXF từ AutoCAD..." (422) | DWG tắt mặc định ở môi trường `production`. | Như trên. Bật DWG chỉ khi đã có công cụ và đã được duyệt. |
| DWG: "Không chuyển được file DWG sang DXF." (422) | File DWG hỏng, quá mới, hoặc công cụ lỗi. | Xuất DXF từ AutoCAD. |
| DWG: "Chuyển DWG quá lâu (vượt N giây)." (422) | File lớn, hoặc công cụ chậm. | Xuất DXF từ AutoCAD. |
| PDF: "PDF chỉ có N trang." (422) | Chọn trang lớn hơn số trang của PDF. | Chọn trang đúng. PDF tối đa 5 trang. |
| Xem trước trống, hoặc "File này chưa có ảnh xem trước." (404) | File không có ảnh xem trước (có thể đã bị xóa theo chính sách lưu giữ 90 ngày). | Tải lại bản vẽ. |
| Ảnh quá lớn, bị từ chối | Vượt `IMAGE_MAX_PIXELS` (mặc định 40 triệu điểm ảnh). | Thu nhỏ ảnh hoặc xuất PDF có độ phân giải vừa phải. |

---

## 4. Phân tích bằng AI và chế độ mô phỏng

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Tải lên ảnh hoặc PDF nhưng kết quả là "Dữ liệu mô phỏng", và là một trong hai bản vẽ mẫu | Chưa có `CLAUDE_API_KEY` trong `.env`, hoặc `ELV_MOCK_AI=1`. Khi chưa có khóa, hệ thống dùng mẫu, và chọn mẫu theo tên file, không phải bản vẽ của bạn. | Người phụ trách máy chủ điền `CLAUDE_API_KEY` vào `.env` (và `ELV_MOCK_AI=0`), rồi chạy `docker compose up -d`. Lưu ý: `restart` không đủ, vì biến môi trường chỉ đọc khi container được tạo. |
| DXF cho kết quả đúng, nhưng ảnh thì không | Bình thường. DXF đọc trực tiếp và không cần AI. Ảnh và PDF mới cần AI. | Với ảnh, xem mục trên. |
| "Bạn đã dùng hết số lượt AI trong hôm nay. Thử lại vào ngày mai." (429) | Đã dùng hết hạn mức ngày (mặc định 50 lượt). | Chờ hạn mức đặt lại (0 giờ UTC, tức 7 giờ sáng giờ Việt Nam). Hoặc dùng bản DXF (không tốn lượt). Người phụ trách máy chủ có thể tăng `AI_CALLS_PER_USER_PER_DAY`. |
| "Bạn đang có một phân tích AI chạy. Chờ phân tích đó xong rồi thử lại." (429) | Mỗi người chỉ được một phân tích AI tại một thời điểm. Phân tích trước vẫn đang chạy (tối đa 180 giây). | Chờ. Đừng bấm phân tích lại nhiều lần. |
| "Máy chủ đang phân tích nhiều bản vẽ bằng AI. Thử lại sau ít phút." (429) | Đã đạt giới hạn `AI_MAX_CONCURRENT` (mặc định 4). | Chờ vài phút rồi thử lại. |
| "Model '...' không hợp lệ hoặc tài khoản không có quyền dùng. Hãy kiểm tra CLAUDE_VISION_MODEL. Nếu vẫn lỗi, thử đặt CLAUDE_VISION_MODEL=claude-sonnet-5-5." (502) | Tên model không đúng, hoặc tài khoản Anthropic chưa được cấp quyền model đó. | Người phụ trách máy chủ đặt `CLAUDE_VISION_MODEL=claude-sonnet-5-5` trong `.env`, chạy `docker compose up -d`. Nếu vẫn lỗi, kiểm tra quyền của tài khoản API. |
| "Khóa API Claude không hợp lệ hoặc không đủ quyền. Kiểm tra CLAUDE_API_KEY." (502) | Khóa sai, khóa đã thu hồi, hoặc có khoảng trắng khi dán. | Dán lại khóa (không có khoảng trắng đầu hoặc cuối), chạy `docker compose up -d`. |
| "API Claude đang quá tải. Thử lại sau ít phút." (502) | Dịch vụ bên ngoài đang bận. | Chờ rồi thử lại. |
| "API Claude phản hồi quá lâu. Thử lại sau." hoặc "Phân tích AI vượt thời gian cho phép. Thử lại với ảnh nhỏ hơn." (502) | Ảnh lớn, nhiều ô, hoặc mạng chậm. Thời hạn mặc định 180 giây cho cả lần phân tích. | Dùng ảnh nhỏ hơn, hoặc chia bản vẽ. Người phụ trách máy chủ có thể tăng `AI_REQUEST_DEADLINE_S` (tối đa 900). |
| "Lỗi khi gọi API Claude. Thử lại sau." (502) | Máy chủ không ra được Internet tới dịch vụ Anthropic (cổng 443), hoặc lỗi khác từ phía dịch vụ. | Kiểm tra máy chủ có ra Internet không (tường lửa, proxy công ty). Xem log `app` (không có nội dung bản vẽ trong log). |
| "AI không đọc được ô nào của ảnh. Thử ảnh rõ hơn." (502) | Ảnh mờ, quá nhỏ, hoặc không phải bản vẽ mặt bằng. | Dùng ảnh rõ hơn, độ phân giải cao hơn. Hoặc xuất DXF. |
| Cảnh báo "Không đọc được số đo để tính tỉ lệ. Dùng tỉ lệ giả định 25 mm/px..." | Bản vẽ không có số đo, hoặc AI không đọc được số đo. Tỉ lệ là giả định. | Vào bước 2, mục **Hiệu chỉnh bằng số đo đã biết**: chọn một bức tường, nhập chiều dài thật, bấm **Tính lại tỉ lệ**. |
| Mặt bằng AI bị to hoặc nhỏ hơn thực tế | Tỉ lệ sai, thường do không có số đo hoặc số đo bị hiểu nhầm. | Như trên. Kiểm tra lại bằng một kích thước đã biết. |
| Diện tích phòng khác với hình vẽ, có cảnh báo "diện tích ... khác hình vẽ" | AI ghi diện tích không khớp đường bao. Hệ thống dùng diện tích tính từ hình. | Kiểm tra đường bao. Sửa phòng cho đúng hình. |
| Phòng có tên hoặc loại sai | AI đọc nhầm nhãn. | Đổi tên và loại trong bước 2. Mọi phòng AI đều cần xác nhận. |
| Cảnh báo "Bỏ qua N mục AI trả về không đúng định dạng." | Thông tin, không phải lỗi. AI trả về một số mục sai cấu trúc và hệ thống bỏ qua. | Thường không cần làm gì. Kiểm tra mặt bằng nếu thấy thiếu tường hoặc phòng. |
| Cảnh báo "N ô không đọc được, kết quả có thể thiếu." | Một ô ảnh bị lỗi, kết quả chỉ đủ một phần. | Phân tích lại (tốn lượt AI) hoặc dùng ảnh rõ hơn. |

---

## 5. Bản vẽ DXF đọc sai đơn vị hoặc sai hình

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Mặt bằng quá nhỏ hoặc quá lớn (gấp 10, 100 hoặc 1000 lần) | Bản vẽ không khai báo đơn vị (`$INSUNITS` bằng 0), hệ thống đoán sai. | Trong AutoCAD, đặt đơn vị bản vẽ là mm, rồi xuất lại DXF. Hoặc, trong bước 2, dùng **Hiệu chỉnh bằng số đo đã biết**. Cảnh báo "units_guessed" nhắc việc này. |
| Cảnh báo "units_guessed" | Hệ thống đoán đơn vị theo số đo kích thước và phạm vi bản vẽ. | Như trên. Xác nhận lại tỉ lệ trước khi dùng. |
| Cảnh báo "units_corrected" | Bản vẽ khai báo đơn vị (ví dụ inch) nhưng số đo cho thấy đơn vị khác (ví dụ mm), hệ thống đã tự dùng đơn vị hợp lý. | Xác nhận kết quả ở bước 2. Nên đặt lại đơn vị trong AutoCAD (lệnh `INSUNITS`) rồi xuất lại DXF. |
| Cảnh báo "units_suspect" | Đơn vị khai báo cho số đo bất thường và không đơn vị nào khác hợp lý hơn. | Kiểm tra tỉ lệ ở bước 2, dùng **Hiệu chỉnh bằng số đo đã biết**. |
| Phòng có màu vàng và hình chữ nhật bao quanh nhãn, không theo đường tường | Tường quanh phòng không khép kín (hở, hoặc lớp tường không nối). Hệ thống dùng hình chữ nhật tạm. | Khép tường quanh phòng trong bản vẽ gốc, hoặc vẽ lại đường bao trong bước 2. |
| Cảnh báo diện tích lệch (mã `dien_tich_lech`, diện tích ghi lệch hơn 5% so với hình) | Đường bao sai hoặc lệch so với tường. | Kiểm tra từng phòng. Diện tích DXF là thông thủy (lòng trong tường), so với diện tích tính theo tâm tường có thể khác 0,5 đến 1,8 m². Đây là bình thường nếu bạn so với bản vẽ tính theo tâm tường. |
| Cửa không hiện hoặc nằm sai | Cửa không nằm trên tường, hoặc lớp cửa không đúng. Cảnh báo `cua_ngoai_tuong` hoặc `cua_khong_co_tuong`. | Sửa vị trí cửa trong bước 2, hoặc đặt lại cửa trên đúng tường. |
| Tường không nối với nhau | Tường vẽ bằng nhiều đoạn không khớp đầu cuối. Cảnh báo `tuong_chua_khep`. | Sửa đầu cuối tường trong bước 2 hoặc trong bản vẽ gốc. |
| Số tường, phòng khác với bản vẽ | Một số đối tượng không đọc được (lớp lạ, khối đặc biệt). | Đây là giới hạn đã biết. Kiểm tra từng tầng, bổ sung trong bước 2. |

---

## 6. Lưu và sửa mặt bằng

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| "Chưa lưu được. Thay đổi vẫn còn trên màn hình." | Mất mạng, máy chủ bận, hoặc lỗi máy chủ. | Bấm **Lưu lại**. Không đóng trang khi còn thay đổi chưa lưu. Nếu lặp lại, báo quản trị viên, kèm mã `X-Request-ID` (mục 8). |
| Khi rời trang, trình duyệt hỏi "Thay đổi chưa được lưu" | Còn thay đổi chưa gửi lên máy chủ. | Chọn ở lại, rồi bấm **Lưu lại**. Sau khi dòng trạng thái báo **Đã lưu**, rời trang. |
| Thay đổi mất sau khi tải lại trang | Lưu thất bại mà bạn không để ý, hoặc đóng trang quá nhanh. | Kiểm tra dòng trạng thái. Luôn chờ "Đã lưu" trước khi rời trang. |
| "Chưa có kết quả phân tích để cập nhật. Hãy phân tích bản vẽ trước." (422) | Lưu cảnh báo khi dự án chưa có kết quả phân tích. | Phân tích bản vẽ ở bước 1 trước. |
| "Dữ liệu không hợp lệ tại trường '...'." (422) | Một giá trị nhập không đúng. Thông báo ghi tên trường. | Sửa giá trị đó (ví dụ bề rộng cửa, tọa độ, số đo) rồi lưu lại. |
| Dự án cũ có nhiều phiên bản, bản cũ biến mất | Vượt 50 phiên bản, hệ thống xóa bản cũ nhất (bản hiện tại không bao giờ bị xóa). | Đây là thiết kế. Giữ lại thay đổi quan trọng bằng cách nhân bản dự án trước khi làm việc lớn. |
| Đã xóa dự án, muốn lấy lại | Xóa là xóa mềm nhưng không có nút khôi phục trên giao diện. File tải lên bị xóa luôn. | Không hoàn tác được từ giao diện. Phải khôi phục từ bản sao lưu (xem `docs/SAO-LUU-KHOI-PHUC.md`). Nên nhân bản trước khi xóa. |
| Không thấy nút Hoàn tác | Chưa có thao tác nào để hoàn tác (hoặc vừa tải lại trang). | Hoàn tác chỉ có trong phiên làm việc hiện tại. |

---

## 7. Máy chủ, Docker và dữ liệu

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `docker compose ps` báo `app` không `healthy`, hoặc `/api/health` trả 503 `"status":"degraded"` | CSDL lỗi, đầy ổ đĩa, hoặc tiến trình treo. | Xem log: `docker compose logs --tail=200 app`. Kiểm tra ổ đĩa (mục dưới). Nếu cần, `docker compose restart app`. |
| `caddy` không `healthy` | Caddy lỗi cấu hình, cổng 80 hoặc 443 bị chiếm, hoặc không khởi động được. | `docker compose logs --tail=200 caddy`. Kiểm tra cổng (DEPLOY.md mục 13). |
| `Thiếu DOMAIN trong .env` hoặc `Thiếu SECRET_KEY` khi chạy `up` | `.env` thiếu biến bắt buộc. | Sửa `.env` (DEPLOY.md mục 4), chạy lại `docker compose up -d`. |
| `SECRET_KEY quá ngắn` | Khóa dưới 32 ký tự. | Tạo khóa mới. Đổi khóa sẽ đăng xuất mọi người. |
| Ổ đĩa đầy, ứng dụng không ghi được | Bản vẽ, bản sao lưu, log Docker chiếm chỗ. | Kiểm tra: `df -h` và `docker system df`. Giảm `RETENTION_DAYS` nếu cần. **Không chạy** `docker volume prune` hay `docker system prune -a` trên máy chủ dữ liệu. Đưa bản sao lưu cũ ra ngoài máy chủ. |
| `Permission denied` khi ghi vào `/data` trong log | Quyền thư mục dữ liệu không đúng uid `10001`. Thường gặp khi volume được tạo từ bản cũ. | Kiểm tra: `docker compose exec app ls -ln /data`. Nếu sai uid, báo người phụ trách. Đừng tự chạy `chmod 777`. |
| Máy chủ khởi động lại, ứng dụng không tự chạy | Dịch vụ Docker không tự bật, hoặc container đã bị dừng thủ công. | Kiểm tra: `systemctl is-enabled docker`. Chạy `docker compose start` nếu cần. Ứng dụng có `restart: unless-stopped`. |
| "Hệ thống gặp lỗi. Vui lòng thử lại sau." (500) | Lỗi không mong muốn trong ứng dụng. | Ghi lại thời điểm và mã `X-Request-ID`. Tìm trong log: `docker compose logs app \| grep <mã>` (trên Linux). Log không có nội dung bản vẽ hay mật khẩu. |
| Log có `unhandled_error` | Lỗi không xử lý được. Log chỉ ghi tên lớp lỗi. | Báo người phụ trách, kèm dòng log (không có nội dung bí mật). |
| `port is already allocated` khi chạy `up` | Cổng 80 hoặc 443 đã có tiến trình khác. | Xem DEPLOY.md mục 13. |
| Tạo quản trị viên bằng `create_admin` không nhập được mật khẩu | Thiếu cờ `-it`. | Chạy lại: `docker compose exec -it app python -m app.create_admin --username <tên>`. |
| `create_admin` báo "tên đăng nhập đã tồn tại" | Tên đã có. | Chọn tên khác. |
| Sau khi đổi `SECRET_KEY`, mọi người bị đăng xuất | Bình thường. Khóa ký cookie đã đổi. | Thông báo người dùng đăng nhập lại. |
| Đổi `DOMAIN` nhưng trang cũ vẫn mở được | Trình duyệt giữ địa chỉ cũ, hoặc hosts file chưa cập nhật. | Cập nhật DNS hoặc hosts. Đổi `DOMAIN` cũng cần cài lại `root.crt` cho tên mới (DEPLOY.md mục 9). |
| Vừa thay đổi `.env` nhưng ứng dụng vẫn dùng giá trị cũ | Biến môi trường chỉ đọc khi container được tạo. | Chạy `docker compose up -d` (không chỉ `restart`). |
| Sửa `ENV=development` trong `.env` nhưng không có tác dụng trong Docker | `docker-compose.yml` đặt `ENV: production`, và biến trong `environment` ghi đè `.env`. | Đây là thiết kế. Đổi `ENV` trong Docker cần sửa `docker-compose.yml`. |

---

## 8. Chạy trên máy phát triển (không dùng Docker)

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Đăng nhập không được qua `http://localhost:8000` | `COOKIE_SECURE=true` khiến cookie không được đặt trên HTTP. | Trong `.env` đặt `COOKIE_SECURE=false`, `ENV=development`, `DOMAIN=localhost`. Chỉ làm vậy trên máy phát triển. |
| "Yêu cầu bị từ chối vì nguồn không được phép." khi dùng giao diện Vite (`localhost:5173`) | `CORS_ORIGINS` chưa có `http://localhost:5173`. | Thêm vào `CORS_ORIGINS`, ví dụ `http://localhost:5173,http://localhost:8000`. Khởi động lại backend. |
| `ENV=test` báo lỗi khi chạy máy chủ thật | Chế độ test chỉ dành cho pytest. | Đặt `ENV=development` cho máy phát triển. |
| Giao diện hiện 503 "Giao diện chưa được build" | Chưa chạy `npm run build` trong `frontend/`. | Chạy `npm ci` và `npm run build`, rồi khởi động lại backend. |
| `pytest` chạy lâu (khoảng 6 đến 7 phút) | Bộ test lớn, có đo độ phủ, có test xử lý file. | Bình thường. Có thể chạy một file: `python -m pytest tests/ten_file.py`. |

---

## 9. Khi cần nhờ hỗ trợ

Gửi cho người phụ trách đủ các thông tin sau (không gửi mật khẩu, `SECRET_KEY`, `CLAUDE_API_KEY`, `.env` hay file bản vẽ):

1. **Triệu chứng** và thông báo nguyên văn trên màn hình.
2. **Thời điểm** xảy ra (giờ và ngày).
3. **Người dùng và thao tác:** ví dụ "bước 1, tải DXF tên ..., bấm Phân tích".
4. **Mã `X-Request-ID`** nếu có (xem trong công cụ nhà phát triển, tab Mạng, hoặc trong log).
5. **Đầu ra của:** `docker compose ps`, `curl -sk https://<DOMAIN>/api/health`, và 100 dòng cuối log `app`.
6. **Phiên bản:** trường `version` trong `/api/health`.
7. **Có khóa AI không** (có hay không, không ghi khóa).

Người phụ trách dùng các thông tin này để tìm dòng log tương ứng. Log được thiết kế không chứa nội dung bản vẽ hay mật khẩu.
