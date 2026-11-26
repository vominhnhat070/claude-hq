# Hướng dẫn sử dụng ELV Planner

Tài liệu này dành cho kỹ sư và người lập phương án. Hướng dẫn đi theo đúng năm bước của giao diện, giải thích các nhãn "giả định" và "cần xác nhận", và liệt kê các quy tắc hệ thống áp dụng. Phần cuối có bảng thuật ngữ.

> **Lưu ý quan trọng.** ELV Planner đưa ra phương án gợi ý. Kết quả phải được kỹ sư kiểm tra trước khi dùng cho báo giá hay thi công. Các con số như góc nhìn camera, mật độ, suy hao tường đang là giả định. Xem mục 5.

---

## 1. Đăng nhập

1. Mở địa chỉ nội bộ của hệ thống trên trình duyệt (ví dụ `https://elv.congty.local`).
2. Nhập **tên đăng nhập** và **mật khẩu** do quản trị viên cấp.
3. Bấm **Đăng nhập**.

Mẹo:

- Tên đăng nhập không phân biệt chữ hoa, chữ thường.
- Mật khẩu do quản trị viên cấp. Nếu quên, nhờ quản trị viên đặt lại (mục 9).
- Phiên đăng nhập sống khoảng 12 giờ. Hết thời gian, hệ thống yêu cầu đăng nhập lại.
- Sau 5 lần sai mật khẩu với một tài khoản trong 15 phút, tài khoản bị khóa tạm từ máy đó. Sau 20 lần sai trong 60 phút, tài khoản bị khóa tạm từ mọi máy. Thông báo sẽ ghi số phút cần chờ. Không có nút mở khóa tạm, chỉ cần chờ hết thời gian.
- Đăng xuất bằng nút **Đăng xuất** trên thanh điều hướng. Đăng xuất sẽ đăng xuất mọi thiết bị đang dùng tài khoản đó.

---

## 2. Quản lý dự án

Trang **Dự án** là danh sách công trình của bạn. Mỗi dự án lưu mặt bằng, thông tin bổ sung và kết quả phân tích của một công trình.

| Thao tác | Cách làm | Ghi chú |
|---|---|---|
| Tạo dự án | Bấm **Tạo dự án mới**, nhập tên, chọn loại công trình (không bắt buộc). | Ví dụ: "Nhà phố Quận 7, 3 tầng". |
| Tìm dự án | Gõ vào ô **Tìm dự án**. | Tìm theo tên hoặc loại công trình. |
| Mở dự án | Bấm **Mở**. | Mở vào bước 1 của dự án. |
| Nhân bản | Bấm **Nhân bản**. | Tạo bản sao với mặt bằng và thông tin bổ sung. File tải lên và kết quả phân tích không được sao chép. |
| Xóa | Bấm **Xóa**, xác nhận. | Không hoàn tác được. File tải lên của dự án cũng bị xóa. |

Quy tắc:

- Người dùng thường chỉ thấy và sửa dự án của mình. Dự án của người khác hiện như không tồn tại.
- Quản trị viên thấy và sửa được mọi dự án.

---

## 3. Năm bước lập phương án

Thanh bước nằm trên đầu trang. Máy tính hiện đủ năm bước, và bấm trực tiếp vào bước để chuyển. Điện thoại hiện "Bước x trên 5" và thanh tiến độ. Chuyển bước bằng nút **Bước tiếp theo** và **Bước trước** ở cuối trang.

### Bước 1: Tải bản vẽ

**Mục tiêu:** đưa bản vẽ mặt bằng vào hệ thống, nhập thông tin bổ sung, rồi bấm **Phân tích bản vẽ**.

**Cách làm:**

1. Kéo thả bản vẽ vào khung, hoặc bấm **Chọn tệp từ máy**.
2. Chờ thanh tiến độ tải lên xong. Tên, loại và dung lượng tệp sẽ hiện ra.
3. (Không bắt buộc) Điền **Thông tin bổ sung** ở cột phải (mục 3.1).
4. Bấm **Phân tích bản vẽ**. Khi xong, hệ thống chuyển sang bước 2.

**Định dạng và dung lượng:**

| Định dạng | Cách xử lý | Lượt AI |
|---|---|---|
| DXF | Đọc trực tiếp: tường, phòng, cửa, kích thước. Nhanh và chính xác hơn. | Không tốn |
| DWG | Chỉ đọc được khi máy chủ có công cụ chuyển đổi và được bật. Thường không có. Nếu gặp lỗi, xuất DXF từ AutoCAD (**Save As** → **DXF**). | Không tốn |
| PDF | Nhận diện bằng AI. Mặc định đọc trang 1. PDF tối đa 5 trang. | Tốn |
| JPG, JPEG, PNG | Nhận diện bằng AI. | Tốn |

Dung lượng tối đa **25 MB** mỗi tệp. File DXF tối đa 20 MB.

**Lời khuyên khi xuất DXF từ AutoCAD:**

- Chọn **DXF ASCII**, không chọn bản nhị phân. Hệ thống không đọc DXF nhị phân.
- Đặt đúng đơn vị bản vẽ (mm). Nếu bản vẽ không khai báo đơn vị, hệ thống đoán theo kích thước toàn bản vẽ và đánh dấu để bạn xác nhận.
- Đặt tên các phòng bằng nhãn chữ (TEXT hoặc MTEXT), ví dụ "Phòng ngủ 1", "WC", "Bếp". Hệ thống nhận biết loại phòng theo từ khóa.
- Các tường nên khép kín quanh phòng. Tường hở khiến phòng bị dựng bằng hình chữ nhật quanh nhãn, và phòng đó cần xác nhận.
- Xóa các layer không cần thiết trước khi xuất để file nhẹ hơn.

**Chế độ mô phỏng (Dữ liệu mô phỏng):** khi hệ thống chưa có khóa AI, hoặc khi bạn bấm một trong hai nút **Nhà ở 1 tầng (mẫu)** và **Showroom 2 tầng (mẫu)**, kết quả lấy từ bản vẽ mẫu. Trên giao diện có nhãn **Dữ liệu mô phỏng**.

- Dữ liệu mô phỏng **không phải** bản vẽ của bạn. Không dùng để báo giá hay thi công.
- Khi chưa có khóa AI, tải lên ảnh hoặc PDF sẽ cho ra một trong hai bản vẽ mẫu, không phải bản vẽ đã tải. Nếu thấy nhà mẫu xuất hiện thay cho bản vẽ của mình, xem mục 11 của `docs/KHAC-PHUC-SU-CO.md`.

#### 3.1. Thông tin bổ sung

Các ô không bắt buộc. Ô để trống sẽ dùng giá trị giả định và được đánh dấu để bạn xác nhận ở bước 2.

| Ô | Ý nghĩa | Giá trị mặc định khi để trống |
|---|---|---|
| Loại công trình | Nhà ở, nhà phố, showroom, văn phòng, kho/nhà xưởng, khác. | Loại đã chọn khi tạo dự án, hoặc "Khác". Giả định. |
| Mức an ninh | Cơ bản, Tiêu chuẩn, Cao. Ảnh hưởng số camera. | Tiêu chuẩn. Giả định. |
| Có camera ngoài trời không | Có hoặc Không. | Có. Giả định. |
| Khu cần quan sát ngoài trời | Cổng, Sân, Bãi xe, Mặt tiền. Hiện khi không chọn "Không". | Mặt tiền. Giả định. |
| Số người dùng wifi đồng thời | Ước tính số thiết bị kết nối cùng lúc vào giờ cao điểm. Từ 0 đến 10.000. | 20 người. Giả định. |
| Chiều cao trần | Đơn vị m hoặc mm. Từ 2,0 m đến 10 m. | 3,0 m. Giả định. |
| Vị trí tủ rack | Chọn phòng đặt tủ rack, hoặc để hệ thống tự đề xuất. | Tự đề xuất. |
| Số ngày lưu hình | Từ 1 đến 365 ngày. | 30 ngày. Giả định. |

Khi bạn bấm **Phân tích bản vẽ**, các ô này được lưu cùng mặt bằng.

#### 3.2. Hạn mức AI

- Mỗi người có **50 lượt AI mỗi ngày** (người phụ trách máy chủ có thể đổi trong cấu hình). Dòng **Còn N lượt AI hôm nay** hiện ở đầu trang.
- Mỗi ô ảnh gửi đi tốn một lượt. Ảnh lớn được cắt thành nhiều ô, tối đa 12 lượt cho một ảnh.
- Lượt được trừ trước khi gọi AI. Nếu AI báo lỗi do hệ thống bên ngoài, lượt được hoàn lại.
- Hạn mức đặt lại vào **0 giờ UTC**, tức **7 giờ sáng** giờ Việt Nam.
- Mỗi người chỉ chạy một phân tích AI tại một thời điểm. Máy chủ cũng giới hạn số phân tích chạy cùng lúc.

### Bước 2: Kiểm tra mặt bằng

**Mục tiêu:** xem lại tường, phòng, cửa và kích thước do hệ thống đọc, sửa những gì chưa đúng, và xác nhận các cảnh báo.

**Cách đọc màn hình:**

- **Tầng:** chọn tầng bằng các nút phía trên. Nút có số kèm theo là số mục cần xác nhận của tầng đó.
- **Khung vẽ:** kéo nền để di chuyển. Cuộn chuột hoặc chụm hai ngón để phóng to, thu nhỏ.
- **Màu vàng:** phần cần bạn xác nhận hoặc sửa (chưa được kiểm tra).
- **Nét đứt:** giá trị giả định do hệ thống tự điền, không đọc từ bản vẽ.
- **Ảnh bản vẽ gốc:** nền mờ phía sau mặt bằng. Bật, tắt bằng nút **Ảnh bản vẽ gốc**. Điều chỉnh độ mờ bằng thanh **Độ mờ ảnh nền**.
- **Hướng Bắc:** ký hiệu **B** trên khung vẽ.

**Công cụ trên thanh công cụ:**

| Nút | Dùng để |
|---|---|
| Chọn và kéo | Chọn tường, phòng, cửa, kích thước. Kéo để di chuyển điểm. |
| Vẽ tường | Chạm điểm đầu, rồi chạm điểm cuối. Thêm tường mới (độ dày mặc định 200 mm). |
| Hoàn tác, Làm lại | Quay lại hoặc tiến tới một thao tác. |
| Lưới, Bắt lưới, Thẳng góc | Bật lưới, hút điểm vào lưới, và ràng buộc tường thẳng góc. |

**Bảng bên phải (trên máy tính) hoặc ngăn dưới (trên điện thoại)** có ba tab:

- **Thuộc tính:** thông tin của phần tử đang chọn.
  - Phòng: tên, loại, diện tích (tính từ đường bao).
  - Tường: chiều dài, độ dày, vật liệu (gạch, bê tông, vách nhẹ), danh sách cửa trên tường. Có thể thêm cửa đi hoặc cửa sổ, chọn cửa chính hoặc cửa phụ, đặt bề rộng và vị trí.
  - Kích thước: số đo. Đổi số đo sẽ kéo đầu kích thước về đúng hình.
  - Mục **Tỉ lệ và cao trần**: cho biết tỉ lệ đang dùng và cho phép đặt lại cao trần. Mục **Hiệu chỉnh bằng số đo đã biết** giúp tính lại tỉ lệ: chọn một bức tường, nhập chiều dài thật của nó, bấm **Tính lại tỉ lệ**. Cả mặt bằng sẽ co giãn theo.
- **Cảnh báo (n):** danh sách việc cần xử lý. Có hai nhóm:
  - Từ lần phân tích: có nút **Xác nhận cảnh báo này**. Bấm khi bạn đã kiểm tra và chấp nhận.
  - Từ kiểm tra mặt bằng: lỗi và cảnh báo của máy chủ, ví dụ tường chưa khép phòng, cửa nằm ngoài tường, cửa không có tường, diện tích lệch trên 5% so với hình vẽ. Bấm vào mục để nhảy tới phần tử.
- **Danh sách:** toàn bộ phòng, tường, cửa, kích thước của tầng đang chọn. Bấm một dòng để chọn.

**Lưu tự động:** thay đổi được lưu sau khoảng 0,8 giây. Dòng trạng thái ghi **Đã lưu lúc hh:mm**. Nếu lưu lỗi, dòng báo **Chưa lưu được** và thay đổi vẫn còn trên màn hình. Bấm **Lưu lại**. Nếu rời trang khi còn thay đổi chưa lưu, trình duyệt sẽ hỏi xác nhận.

**Phím tắt (trên máy tính):**

| Phím | Tác dụng |
|---|---|
| Ctrl+Z | Hoàn tác |
| Ctrl+Y, hoặc Ctrl+Shift+Z | Làm lại |
| Delete hoặc Backspace | Xóa phần tử đang chọn |
| Esc | Bỏ chọn và về công cụ Chọn và kéo |

**Quy trình kiểm tra đề nghị:**

1. Chọn từng tầng, xem phòng nào có màu vàng.
2. Mỗi phòng vàng: kiểm tra tên, loại và đường bao so với bản vẽ gốc (bật **Ảnh bản vẽ gốc**).
3. Kiểm tra tỉ lệ. Nếu không chắc, dùng **Hiệu chỉnh bằng số đo đã biết** với một kích thước ghi rõ trên bản vẽ.
4. Kiểm tra cao trần, rồi bấm **Áp dụng cao trần** nếu cần.
5. Xử lý các cảnh báo, xác nhận những mục đã đúng.
6. Chờ thanh trạng thái báo **Đã lưu**.

Sau bước này, nếu mặt bằng vẫn còn màu vàng, bước 3 chưa thể đưa ra đề xuất đáng tin. Hệ thống không chặn bạn chuyển bước, nhưng nên sửa trước.

### Bước 3: Duyệt camera và wifi (đang phát triển)

**Trạng thái:** giao diện chưa có. Màn hình hiện "Sẽ có ở giai đoạn sau". Máy chủ đã có thuật toán đề xuất camera, wifi và rack theo quy tắc (mục 5). Phần này sẽ hiển thị vị trí thiết bị theo từng tầng, cho phép kéo thả, và kiểm tra ràng buộc trước khi áp dụng.

### Bước 4: Tuyến dây (đang phát triển)

**Trạng thái:** giao diện chưa có. Chưa làm các phần sau: tuyến cáp hình sao, kiểm tra 90 m trên đường đi thực, tách cáp điện 200 mm, phân bổ thùng cáp 305 m, và tính NVR và ổ cứng.

### Bước 5: Tải xuống (đang phát triển)

**Trạng thái:** giao diện chưa có. Chưa có xuất DXF, Excel hay PDF.

---

## 4. Thiết bị đề xuất và ràng buộc khi lưu

Máy chủ kiểm tra các ràng buộc sau khi lưu thiết kế qua API. Khi giao diện bước 3 có sẵn, ràng buộc cũng áp dụng khi bạn sửa thiết bị bằng tay.

**Lỗi cứng, không lưu được:**

| Lỗi | Ý nghĩa |
|---|---|
| Camera trong phòng cấm | Không đặt camera trong **phòng ngủ**, **WC** hoặc **phòng thay đồ**. Kiểm tra theo vị trí hình học, kể cả khi thiết bị ghi nhầm tên phòng. |
| Trên hoặc trong tường | Thiết bị nằm trong bề dày tường. |
| Ngoài mặt bằng | Thiết bị phải nằm trong mặt bằng. |
| Tầng không tồn tại | Thiết bị gán cho tầng không có trong mặt bằng. |
| Trùng mã | Hai thiết bị cùng mã. |
| Dữ liệu sai | Dữ liệu thiết bị không đúng định dạng. |

**Cảnh báo, vẫn lưu được:**

| Cảnh báo | Ý nghĩa |
|---|---|
| Trùng vị trí | Hai thiết bị cùng tầng cách nhau dưới 1 m. |
| Sát tường | Thiết bị cách mép tường dưới 150 mm. |
| Thiếu rack | Chưa có tủ rack trong phương án. |
| Wifi chưa phủ | Hơn 10% khu mở chưa được sóng wifi phủ. |
| Cửa chính hoặc hành lang phủ thấp | Dưới 90% vùng cần quan sát được camera nhìn thấy. |
| Tuyến vượt 90 m | Tuyến cáp ước tính vượt giới hạn kênh ngang 90 m. |

---

## 5. Giả định, cần xác nhận, quy tắc cứng và quy tắc kỹ thuật

### 5.1. Giả định

Mọi giá trị do hệ thống tự điền (không đọc từ bản vẽ, không do bạn nhập) đều được đánh dấu **giả định**. Trên giao diện:

- Ô giả định hiện dòng chữ "Mặc định (giả định): ...".
- Phần tử giả định có nét đứt trên khung vẽ.
- Thiết bị đề xuất có cờ giả định, cho đến khi bạn khóa (khi giao diện bước 3 có sẵn).

Giả định không có nghĩa là sai. Nó có nghĩa là chưa được ai kiểm tra. Hãy xác nhận trước khi dùng cho báo giá.

### 5.2. Cần xác nhận

Phòng, tường và cửa do nhận diện ảnh (AI) đều được đánh dấu **cần xác nhận**, màu vàng. Phòng do hệ thống dựng tạm bằng hình chữ nhật quanh nhãn cũng cần xác nhận. Đường tường hở, diện tích lệch, tỉ lệ đoán và đơn vị đoán đều tạo cảnh báo.

Xác nhận nghĩa là bạn đã kiểm tra và chấp nhận phần tử đó. Trong bước 2, bấm **Xác nhận cảnh báo này** hoặc sửa phần tử cho đúng.

### 5.3. Quy tắc cứng

Các quy tắc này được máy chủ áp dụng, không thể tắt từ giao diện:

- **Không đặt camera trong phòng ngủ, WC, phòng thay đồ.** Đây là yêu cầu của dự án.
- **Không đặt thiết bị trên hoặc trong tường.**
- **Thiết bị phải nằm trong mặt bằng.**

### 5.4. Quy tắc kỹ thuật (nguồn và giả định)

Giá trị kỹ thuật nằm trong `backend/app/config/rules.json`. Mỗi giá trị có nguồn (`source`) và cờ giả định (`assumed`). Một số giá trị chính:

| Nội dung | Giá trị | Nguồn |
|---|---|---|
| Góc nhìn camera dome | 100° | Yêu cầu dự án |
| Góc nhìn camera thân | 90° | Yêu cầu dự án |
| Tầm nhận diện camera dome | 6 đến 8 m (dùng 6 m để báo phủ) | Yêu cầu dự án |
| Tầm camera thân | 6 đến 30 m (dùng 30 m để báo phủ) | Yêu cầu dự án |
| Số AP wifi | 1 AP cho 100 đến 150 m², 25 đến 30 người | Yêu cầu dự án |
| Khoảng cách AP | 10 đến 15 m | Yêu cầu dự án |
| Bán kính phủ của AP | 8 đến 10 m | Yêu cầu dự án |
| Kênh cáp ngang tối đa | 90 m | TIA-568 và yêu cầu dự án |
| Tách cáp mạng và cáp điện | 200 mm | Yêu cầu dự án |
| Thùng cáp | 305 m | Yêu cầu dự án |
| Dự phòng NVR | 20% | Yêu cầu dự án |
| Mật độ camera theo mức an ninh | Giả định | Chưa có tiêu chuẩn nội bộ |
| Suy hao qua tường | Giả định (gạch 10 dB, bê tông 15 dB, vách nhẹ 4 dB) | Chưa đo thực tế |
| Số mũ suy hao đường truyền | 3,5 | Giả định |
| Công suất PoE mỗi thiết bị | Giả định (dome 12 W, thân 15 W, AP 15 W) | Thay bằng số trong datasheet khi chọn thiết bị |

Chi tiết và các giả định khác, xem `ASSUMPTIONS.md`.

---

## 6. Chế độ mô phỏng

Chế độ mô phỏng dùng khi chưa có khóa AI, hoặc khi bạn muốn thử giao diện bằng bản vẽ mẫu.

- Bản vẽ mẫu: **Nhà ở 1 tầng** và **Showroom 2 tầng**. Đây là dữ liệu giả lập, không phải hồ sơ công trình thật.
- Nhãn **Dữ liệu mô phỏng** xuất hiện ở bước 1, bước 2 và trong danh sách lần phân tích gần nhất.
- Không tốn lượt AI.
- Không dùng để báo giá hay thi công.

---

## 7. Quản lý dự án và phiên bản

- Mỗi lần **lưu thay đổi mặt bằng hoặc thiết kế**, máy chủ tạo một **phiên bản** mới. Lưu tự động cũng tạo phiên bản, nên một dự án có thể có nhiều phiên bản trong một ngày.
- Mỗi dự án giữ tối đa **50 phiên bản**. Khi vượt, bản cũ nhất bị xóa. Bản hiện tại không bao giờ bị xóa.
- Đổi tên dự án, đổi thông tin bổ sung và xác nhận cảnh báo **không** tạo phiên bản.
- Khôi phục một phiên bản cũ sẽ tạo một phiên bản mới (không xóa bản cũ). API khôi phục đã có. Giao diện để xem và khôi phục phiên bản **chưa có**, sẽ bổ sung sau.
- File tải lên quá 90 ngày sẽ tự xóa. Khi file bị xóa, ảnh xem trước không còn. Muốn phân tích lại, tải lại bản vẽ.

---

## 8. Tài khoản và phân quyền

Có hai vai trò.

| Việc | Người dùng | Quản trị viên |
|---|---|---|
| Xem và sửa dự án của mình | Có | Có |
| Xem và sửa dự án của người khác | Không (hiện như không tồn tại) | Có |
| Trang **Quản trị người dùng** | Không | Có |

Trang **Quản trị người dùng** (chỉ quản trị viên thấy trong thanh điều hướng) cho phép:

- **Thêm người dùng.** Nhập tên đăng nhập (3 đến 64 ký tự, chỉ gồm chữ không dấu, số, dấu chấm, gạch dưới, gạch ngang), họ và tên, mật khẩu ban đầu (tối thiểu 10 ký tự), vai trò.
- **Đổi vai trò** giữa Người dùng và Quản trị viên.
- **Khóa** tài khoản. Tài khoản bị khóa không đăng nhập được, và phiên đang chạy sẽ hết hiệu lực ngay. Dùng khóa thay vì xóa khi nhân sự nghỉ việc. Không có chức năng xóa tài khoản trên giao diện.
- **Mở khóa** tài khoản đã bị khóa.
- **Đặt lại mật khẩu** cho người dùng. Mật khẩu cũ mất hiệu lực, và mọi phiên đang chạy của người đó bị đăng xuất. Gửi mật khẩu mới qua kênh an toàn.

Quy tắc:

- Quản trị viên **không thể** tự khóa hoặc tự hạ quyền chính tài khoản của mình.
- Nên luôn có ít nhất hai quản trị viên.

---

## 9. Mẹo sử dụng trên điện thoại và máy tính bảng

- **Ngăn thuộc tính** nằm dưới cùng màn hình. Bấm vào thanh để mở. Số cảnh báo hiện ở đầu thanh.
- **Di chuyển bản vẽ:** kéo nền bằng một ngón. **Phóng to, thu nhỏ:** chụm hai ngón.
- **Vẽ tường:** chọn **Vẽ tường**, chạm điểm đầu, rồi chạm điểm cuối.
- Các nút có chiều cao tối thiểu 44 px, dễ chạm bằng ngón tay.
- Phím tắt không có trên điện thoại. Dùng nút **Hoàn tác** và **Làm lại** trên thanh công cụ.
- Điện thoại dùng mạng Wi-Fi công ty. Khi dùng 4G hoặc 5G, hệ thống có thể không truy cập được nếu mạng không kết nối vào mạng nội bộ.

---

## 10. Thuật ngữ

| Thuật ngữ | Giải thích |
|---|---|
| **Camera dome** | Camera gắn trần, hình bán cầu. Trong hệ thống, góc nhìn 100°. |
| **Camera thân** | Camera hình trụ (bullet), gắn tường hoặc cột. Góc nhìn 90°. |
| **AP** (Access Point) | Điểm truy cập wifi. Thiết bị phát sóng wifi nối vào mạng có dây. |
| **Rack** | Tủ đặt thiết bị mạng và đầu ghi hình (NVR, switch, bộ chia nguồn). |
| **Tuyến cáp** | Đường cáp đi từ thiết bị đến rack. |
| **Thùng cáp** | Cuộn cáp nguyên thùng. Thường 305 m cho cáp Cat6. |
| **FOV** (Field of View) | Góc nhìn của camera, tính bằng độ. Góc càng rộng, phủ càng nhiều nhưng ảnh xa càng nhỏ. |
| **DORI** | Chuẩn phân loại mức quan sát của camera: Detection (phát hiện), Observation (quan sát), Recognition (nhận dạng), Identification (nhận diện). Hệ thống hiện dùng khoảng nhận diện theo yêu cầu dự án, chưa có bảng DORI riêng. |
| **PoE** (Power over Ethernet) | Cấp nguồn cho thiết bị qua cáp mạng, không cần ổ điện riêng. Switch PoE phải đủ công suất. |
| **NVR** (Network Video Recorder) | Đầu ghi hình IP, nhận luồng từ camera qua mạng và lưu lại. |
| **Cat6** | Cáp đồng xoắn đôi chuẩn Category 6, dùng cho mạng và cấp nguồn PoE. |
| **TIA-568** | Tiêu chuẩn cabling cho hệ thống mạng. Kênh cáp ngang tối đa 90 m (không tính dây nhảy). |
| **Thông thủy** | Diện tích tính theo lòng trong tường, không tính độ dày tường. Diện tích phòng đọc từ DXF là thông thủy. |
| **Tâm tường** | Đường giữa của tường. Mẫu bản vẽ lưu tọa độ theo tâm tường. |
| **Mm/px** | Tỉ lệ bản vẽ: mỗi điểm ảnh tương ứng bao nhiêu mm. Dùng khi đọc ảnh và PDF. |
| **Giả định** | Giá trị do hệ thống tự điền, chưa được kiểm tra. |
| **Cần xác nhận** | Phần tử cần kỹ sư kiểm tra và chấp nhận (tô vàng). |
| **Mức an ninh** | Cơ bản, Tiêu chuẩn, Cao. Quyết định mật độ camera theo diện tích. |
| **Dữ liệu mô phỏng** | Kết quả lấy từ bản vẽ mẫu, không phải bản vẽ của bạn. |
| **Lượt AI** | Một ô ảnh được gửi đi nhận diện. Hạn mức theo ngày. |
| **Mặt bằng** | Bản vẽ đã được hệ thống đọc thành các tầng, phòng, tường, cửa, kích thước. |

---

## 11. Gặp lỗi?

Xem [docs/KHAC-PHUC-SU-CO.md](KHAC-PHUC-SU-CO.md). Khi nhờ hỗ trợ, gửi kèm thông báo lỗi nguyên văn và thời điểm xảy ra. Không gửi mật khẩu hay file bản vẽ qua chat.
