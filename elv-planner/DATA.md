# ELV Planner: mô hình dữ liệu

Tài liệu ngắn cho phần dữ liệu của ELV Planner. Đơn vị nội bộ là **mm**. Mọi nhãn và tên phòng dùng tiếng Việt có dấu.

## 1. Chọn kho lưu trữ

| Loại dữ liệu | Nơi lưu | Lý do |
|---|---|---|
| Mặt bằng (`plan`), thiết kế (`design`) | JSON, kiểm tra bằng JSON Schema | Cấu trúc hình học lồng nhau, dễ diff, dễ trao đổi với bước nhập DXF/AI. |
| Quy tắc kỹ thuật | `backend/app/config/rules.json` | Một file duy nhất, có schema kiểm tra, sửa tay được, có ghi nguồn và cờ giả định. |
| Dự án, phiên bản, người dùng, nhật ký | SQLite (mặc định), PostgreSQL khi đặt `DATABASE_URL` | Ứng dụng nội bộ, ít người dùng đồng thời. Chi tiết bảng xem `backend/app/db_models.md`. |

Lý do không chọn PostgreSQL ngay: chưa có yêu cầu nhiều người ghi đồng thời hay truy vấn không gian phức tạp. Khi cần, chuyển `DATABASE_URL` là đủ.

## 2. File schema

| File | Nội dung |
|---|---|
| `backend/app/schemas/plan.schema.json` | Mặt bằng vector: dự án, tầng, phòng, tường, lỗ mở (cửa đi/cửa sổ), kích thước đọc được, cầu thang, trục đứng, vị trí rack gợi ý. |
| `backend/app/schemas/design.schema.json` | Thiết bị (camera dome/thân, AP, rack), tuyến cáp Cat6 hình sao, phân bổ thùng 305 m, thông số biểu mẫu. |
| `backend/app/schemas/rules.schema.json` | Schema của `rules.json`. Mỗi tham số có `value`, `unit`, `source`, `note`, `assumed`. |
| `backend/app/config/rules.json` | Toàn bộ quy tắc camera, wifi, cáp, TIA, NVR, ổ cứng, PoE, vật tư, nhãn loại phòng. |

Quy ước chung:

- Mọi đối tượng có `assumed_fields` là danh sách tên trường do hệ thống tự điền (không đọc từ bản vẽ). Mặt bằng cũng có cờ này ở cấp dự án và cấp tầng. Giao diện nên tô khác các trường này để người dùng xác nhận.
- Mỗi phòng, tường, lỗ mở, kích thước có `confidence` (0 đến 1). Phòng hoặc tường có `needs_confirmation: true` cần người dùng kiểm tra.
- Mã loại phòng (`type`) là mã ASCII, ví dụ `phong_ngu`, `wc`, `phong_thay_do`. Nhãn tiếng Việt nằm trong `rules.json` mục `room_types`. Hai nơi phải khớp nhau, và script mẫu kiểm tra điều này.
- `design.schema.json` chỉ kiểm tra cấu trúc. Các ràng buộc như khoảng cách 90 m, tách cáp điện 200 mm, mật độ camera được tính bởi backend theo `rules.json`.

## 3. Mô hình mặt bằng (tóm tắt)

```
project  {id, name, unit="mm", ceiling_height_mm (mặc định 3000, assumed), north_deg, source, assumed_fields}
floors[] {id, name, elevation_mm, assumed_fields,
  rooms[]          {id, name, type, polygon[[x,y]...], area_m2, confidence, needs_confirmation, assumed_fields}
  walls[]          {id, p1, p2, thickness_mm, material (gach|be_tong|vach_nhe), confidence, needs_confirmation, assumed_fields}
  openings[]       {id, kind (cua_di|cua_so), wall_id, center_mm, width_mm, role (chinh|phu), confidence, assumed_fields}
  dimensions[]     {id, p1, p2, value_mm, read, confidence, assumed_fields}
  stairs[]         {id, polygon, direction_deg, to_floor_id, confidence, assumed_fields}
  risers[]         {id, kind (gieng_ky_thuat|truc_cap_dung|ong_ky_thuat), position_mm, size_mm, through_floor_ids[], confidence, assumed_fields}
                   (cùng id có thể khai báo ở nhiều tầng với position_mm riêng của từng tầng; tầng không khai báo dùng chung tọa độ)
  rack_candidates[]{id, position_mm, room_id, score, note, confidence, assumed_fields}
}
```

Quy ước hình học: tọa độ `[x, y]` tính bằng mm. Tường khai báo theo đường tâm (`p1`, `p2`), chỉ nằm ngang hoặc dọc. Lỗ mở khai báo bằng tâm (`center_mm`) và bề rộng, nằm trên đường tâm của tường (`wall_id`). Phòng khai báo bằng đa giác, thường là hình chữ nhật theo đường tâm tường.

## 4. Mô hình thiết kế (tóm tắt)

- `form_inputs`: loại công trình, mức an ninh, khu cần quan sát (ngoài trời), số người dùng wifi, cao trần, vị trí rack, số ngày lưu hình. Mỗi giá trị là `{value, assumed}`.
- `devices[]` (hình dạng theo hợp đồng đề xuất, đổi từ `kind`/`x_mm` ở bản trước; chưa có dữ liệu thật nên không cần migration): `id` (bằng `code`, ví dụ `CAM-D01`, `CAM-B01`, `AP-01`, `RACK-01`), `code`, `type` (`camera_dome`, `camera_body`, `ap`, `rack`), `floor_id`, `room_id`, `room_name`, `x`, `y` (mm), `direction_deg` (0 = Bắc, theo chiều kim đồng hồ), `reason`, `locked`, `assumed`, và tùy loại: `fov` `{angle_deg, range_mm, dir_deg}` cho camera, `coverage` `{radius_mm}` cho AP. Schema: `schemas/design.schema.json`.
- `cable_runs[]`: `id`, `device_id`, `to_device_id` (thường là rack), `polyline_mm` (có thể qua nhiều tầng), `horizontal_mm`, `vertical_mm`, `spare_mm`, `total_mm`, `tia_status` (`dat_chuan`, `canh_bao`, `vuot_90m`, `thieu_du_lieu`), `bin_id`.
- `bins[]`: thùng 305 m (`length_mm` = 305 000), danh sách tuyến cắt từ thùng (`cut_runs`), `used_mm`, `remaining_mm`.

## 5. Quy tắc (`rules.json`)

Nguồn từng giá trị ghi rõ trong trường `source`:

- `Yêu cầu dự án (brief)`: camera dome 100°, nhận diện 6 đến 8 m; camera thân 90°, tầm 6 đến 30 m; cấm đặt camera ở phòng ngủ, WC, phòng thay đồ; wifi 1 AP cho 100 đến 150 m² (25 đến 30 người), phòng kín 1 AP, AP cách nhau 10 đến 15 m, bán kính 8 đến 10 m; cáp 300 mm (dome/AP), 600 mm (camera thân), dự phòng 3000 mm tại rack và 500 mm tại thiết bị, hao hụt 10%, thùng 305 m; TIA 90 m, tách điện 200 mm, ống 40%, máng 50%; NVR bậc 4/8/16/32, dự phòng 20%; 4 Mbps, 30 ngày; RJ45 2 đầu/tuyến cộng 20%; ống PVC 2,9 m; kẹp 0,8 m.
- `TIA-568` (kênh 90 m): tham chiếu chuẩn, đã ghi trong nguồn.
- `giả định`: mật độ camera theo mức an ninh, suy hao qua tường, chuẩn PoE và công suất mỗi thiết bị, ngưỡng tải switch 80%. Các giá trị này có `assumed: true`. Chưa đối chiếu với số liệu của hq-researcher, cần xác nhận trước khi dùng cho báo giá.

Công thức ghi trong `storage.bitrate_mbps`: 4 Mbps x 86 400 s / 8 = 43,2 GB mỗi kênh mỗi ngày. Chưa tính hệ số nén thực tế.

## 6. Dữ liệu mẫu

Thư mục `elv-planner/samples/`. Toàn bộ là dữ liệu giả lập, không phải hồ sơ thật. Số đo là giả định.

| File | Nội dung |
|---|---|
| `nha-o-1-tang.plan.json` | Nhà ở 1 tầng, 99,8 m² trong nhà. Có phòng ngủ 1 và 2, WC, bếp, phòng khách, hành lang, kho, cổng và sân. Có 1 rack gợi ý. |
| `nha-o-1-tang.dxf` | Bản vẽ tương ứng. |
| `showroom-2-tang.plan.json` | Showroom 2 tầng, 384 m² trong nhà (192 m² mỗi tầng). Có thu ngân, kho, khu trưng bày, WC, phòng họp, văn phòng, cầu thang `CT-01`/`CT-02`, trục kỹ thuật `TD-01` xuyên qua hai tầng, rack `RK-01` ở tầng 1. |
| `showroom-2-tang.dxf` | Bản vẽ tương ứng. Tầng 2 được dịch sang phải 22 000 mm trong DXF để không chồng lên tầng 1. Tọa độ trong JSON không đổi. |
| `make_samples.py` | Sinh cả 4 file trên và chạy kiểm tra. |
| `nha-o-1-tang.design.json` | Thiết kế mẫu: 13 thiết bị (kể cả rack), 12 tuyến, 1 thùng, bảng vật tư. Sinh bằng pipeline thật (đề xuất, sau đó tính cáp). |
| `showroom-2-tang.design.json` | Thiết kế mẫu: 28 thiết bị (kể cả rack), 27 tuyến, 2 thùng, bảng vật tư. Biểu mẫu `building_type = showroom`. |
| `make_designs.py` | Sinh hai file `*.design.json` (tất định, chạy `python samples/make_designs.py`). Tự kiểm tra theo `design.schema.json`. |

DXF: `$INSUNITS = 4` (mm), phiên bản R2013, font `arial.ttf`. Các layer: `TUONG` (tường), `CUA` (cửa đi có cung mở, cửa sổ ba vạch), `CHU` (tên phòng và diện tích), `KICHTHUOC` (kích thước), `SAN` (sân), `CAU_THANG`, `TRUC_DUNG`, `THIET_BI` (rack).

Chạy lại mẫu (cần `pip install ezdxf jsonschema`):

```
cd elv-planner/samples
python make_samples.py
```

Script kiểm tra: schema draft 2020-12 của `plan.schema.json`; trùng `id`; lỗ mở nằm trên đúng tường; `area_m2` khớp đa giác; mã loại phòng khớp `rules.json`; cầu thang và trục trỏ tới tầng có thật; DXF đọc lại được bằng ezdxf, `$INSUNITS = 4`, đủ layer, đủ nhãn phòng.

## 7. Kết quả kiểm tra (lần chạy cuối)

- `rules.json` hợp lệ với `rules.schema.json`. Ba schema đều đạt kiểm tra metaschema draft 2020-12.
- `nha-o-1-tang`: schema, tham chiếu chéo, DXF đạt. 8 phòng, 25 đoạn tường, 8 cung cửa đi, 23 nhãn chữ.
- `showroom-2-tang`: schema, tham chiếu chéo, DXF đạt. 18 phòng (2 tầng), 48 đoạn tường, 18 cung cửa đi, 51 nhãn chữ.

## 8. Việc còn lại

- Chưa có số liệu chính thức cho các giá trị `giả định`. Cần đối chiếu với hq-researcher hoặc datasheet trước khi báo giá.
- Chưa có parser đọc DXF thật. Mẫu DXF chỉ dùng để kiểm thử đầu ra. Bước nhập bản vẽ thật sẽ cần thêm.
- Migration Alembic đã có: `0001_schema_ban_dau` (schema ban đầu) và `0002_session_version_va_han_muc_ai` (cột `users.session_version`, bảng `ai_quota_daily`). Chạy tự động khi khởi động app. Mỗi thay đổi schema phải có migration mới. Test `test_schema_khop_voi_model` (backend/tests/test_migrations.py) kiểm tra schema sau migration khớp với model.

## 10. API nhập mặt bằng (tóm tắt)

- `POST /api/projects/{id}/upload`: tải lên một file (multipart). Trả `file_id`, `kind`, `name`, `size`.
- `GET /api/projects/{id}/files/{file_id}/preview`: ảnh xem trước PNG.
- `POST /api/projects/{id}/analyze`: nhận diện. Body `{file_id, known_scale_mm_per_px?, mock?, page?}`. Trả `plan`, `warnings`, `scale`, `source` (`dxf`, `ai`, `mock`) và `ai_calls_remaining_today`. **Không tự lưu mặt bằng.** Kết quả được lưu trong `projects.analysis_json` chỉ khi có lần analyze thành công (cột tóm tắt), còn `plan` phải được giao diện lưu bằng `PUT /api/projects/{id}` (khóa `plan`), kèm `analysis` nếu muốn lưu xác nhận cảnh báo.
- `POST /api/plan/validate`: kiểm tra logic plan, không ghi gì.

Diện tích phòng trong `plan` là thông thủy (từ DXF). Phòng do AI tạo ra luôn có `needs_confirmation = true`.

Từ giai đoạn C: `POST /api/projects/{id}/analyze` với bản vẽ DXF không có phòng nào đọc được trả 422 "Không tìm thấy phòng nào trong bản vẽ". Mô phỏng (mock) không bị ảnh hưởng.

## 11. API đề xuất thiết bị (giai đoạn C, hợp đồng)

Thuần quy tắc, không tốn lượt AI, tất định (cùng đầu vào cho cùng kết quả). Mã lỗi và tên trường cố định.

- `POST /api/projects/{id}/proposal` với body `{}` (trường lạ bị 422). Dùng mặt bằng hiện tại và `form_inputs` đã lưu. Không có mặt bằng có phòng thì 409 "Chưa có mặt bằng để đề xuất. Hãy nhập hoặc phân tích bản vẽ trước.". Trả:
  `{devices: [...], rack: {device_id, floor_id, reason}, summary: {cameras, aps, by_type: {camera_dome, camera_body, ap, rack}}, warnings: [{code, message, severity, ref}], assumptions: [string]}`.
  Mỗi phần tử của `devices` có dạng mục "devices[]" ở mục 4.
- `POST /api/projects/{id}/proposal` với `{"from_drawing": true}`: lấy đúng thiết bị và rack đã vẽ trong bản vẽ DXF đã phân tích (`analysis.elv_layout`), không tự đề xuất vị trí. Chưa phân tích bản vẽ có thiết bị thì 409. Bản vẽ chưa có rack thì chỉ rack được đề xuất (cảnh báo `rack_de_xuat`). Ổ mạng chưa có loại thiết bị nên chỉ báo (`o_mang_chua_tinh`). Trả thêm `source: "drawing"`.
- `POST /api/projects/{id}/analyze` (DXF) trả thêm `elv_layout` khi bản vẽ có thiết bị ELV: `{devices[], rack|null, data_outlets[], trays[{floor_id, points}]}`, và đưa trục đứng vào `plan.floors[].risers`. Nhận theo quy ước tên lớp và block (`backend/app/analysis/elv_layout.py`): camera (camera, cctv), AP (access point, wifi), ổ mạng (rj45, "ổ cắm mạng", data), rack (lớp có "rack"), trục đứng (vòng tròn nhỏ trên lớp rack, trục, riser, giếng), máng cáp (lớp "máng cáp", tray). Trục đứng ghép giữa các tầng theo vị trí tương đối so với góc dưới-trái mặt bằng từng tầng (lệch tối đa 1,5 m). `elv_layout` được lưu trong `projects.analysis_json`.
- `POST /api/projects/{id}/proposal/validate` với body `{devices: [...]}` (trường lạ bị 422). Trả `{errors: [{code, message, device_id}], warnings: [...]}`. Không ghi gì.
  Mã lỗi cứng (`errors`): `phong_cam_cam` (camera trong phòng ngủ, WC, phòng thay đồ, kiểm tra theo hình học, kể cả khi `room_id` ghi phòng khác), `tren_tuong` (nằm trên hoặc trong bề dày tường), `ngoai_mat_bang`, `tang_khong_co`, `trung_ma`, `du_lieu_sai`.
  Mã cảnh báo (`warnings`): `trung_vi_tri`, `thieu_rack`, `sat_tuong`, `phong_khong_ton_tai`.
- `PUT /api/projects/{id}` với `design`: nếu thiết bị vi phạm ràng buộc cứng ở trên thì 422 tiếng Việt (thông báo của lỗi đầu tiên). Đây là ràng buộc phía server, không phụ thuộc giao diện.

Cảnh báo của đề xuất (không phải ràng buộc cứng): `wifi_chua_phu` (khu mở chưa phủ quá 10%), `cua_chinh_phu_thap` và `hanh_lang_phu_thap` (dưới 90% vùng cần phủ), `vuot_90m` (tuyến cáp ước tính vượt 90 m), `khu_ngoai_troi_khong_tim_thay`, `khu_ngoai_troi_khong_dat_duoc`, `camera_khong_dat_duoc`, `phong_khong_ton_tai`.

## 12. API đi cáp, đóng thùng, vật tư (giai đoạn D, hợp đồng)

Mã nguồn: `backend/app/cabling/` (graph, routes, lengths, tia, bins, bom, service) và `backend/app/routers/cabling.py`. Thuần quy tắc, không tốn lượt AI, tất định. Số liệu lấy từ `rules.json` (mục `cable`, `tia`, `nvr`, `storage`, `poe`, `materials`, `rack`).

- `POST /api/projects/{id}/cabling` với body `{}` hoặc `{overrides: {run_id: {horizontal_mm?, vertical_mm?, slack_mm?}}}` (trường lạ bị 422). Không ghi gì vào dự án. Dùng `design.devices` đã lưu (đề xuất đã áp dụng), mặt bằng hiện tại và `form_inputs` đã lưu.
  - Chưa có thiết bị đã lưu: 409 "Chưa có thiết bị để đi cáp. Hãy đề xuất và lưu thiết bị trước.". Chưa có rack: 409 "Chưa có rack. Cáp cần điểm kết thúc ở rack.".
  - `overrides` sai (tuyến không tồn tại, trường lạ, số âm, vượt 1 000 000 mm): 422 tiếng Việt.
  - Sửa tay đã lưu trong `design.cable_runs[].manual_fields` được giữ lại khi tính lại, kể cả khi body không gửi `overrides`.
- Trả về:
  - `runs`: mỗi tuyến một mục. `id` = `RUN-{mã thiết bị}`, `code` = `CAT6-{mã thiết bị}`, `device_id`, `device_code`, `device_type`, `floor_id`, `to_device_id` (rack), `color` (`camera` đỏ, `wifi` xanh), `polyline` (`[[x, y], ...]` mm), `polyline_floors` (mã tầng từng điểm), `polyline_mm` (`[{floor_id, point}]`, dạng lưu), `horizontal_mm`, `vertical_mm`, `slack_mm` (cùng giá trị với `spare_mm`), `waste_pct`, `total_mm`, `total_m` (sau hao hụt, làm tròn lên 0,1 m), `tia_status` (`dat_chuan`, `canh_bao`, `vuot_90m`, `khong_co_duong`, `loi_khac`), `tia` (`{status: ok|warning|error, code, message}`), `bin_id`, `bin` (`{index, offset_m}`), `label_hits` (tên phòng bị tuyến đè lên), `crossings` (số giao cắt với tuyến khác), `manual_fields`.
  - `bins`: `[{id: "BIN-01", index, length_mm: 305000, cut_runs, used_mm, remaining_mm, remaining_m, runs: [{run_id, length_m}]}]`. Thùng 305 m, first-fit giảm dần, mỗi tuyến đúng một thùng, không nối cáp.
  - `bom`: `{items: [{group, code, name, unit, qty, formula, assumed}], nvr, storage, poe, switch, rack, rj45, patch_cords, conduit}`. Mã dòng: `NVR`, `HDD`, `SW-POE`, `RACK`, `CAT6`, `RJ45`, `PATCH`, `PVC`, `CLIP`, `JBOX`, `RUOT-GA`, và `MANG` khi có đoạn đi máng.
  - `tia`: `{ok, errors: [{code, message, ref}], warnings: [...], longest: {run_id, length_m, limit_m} | null, power: {status, message, violations}}`. `ok` là `true` khi không có lỗi đỏ.
  - `infrastructure`: `{segments: [{edge, length_m, cables, kind: ong|mang, size, fill_pct}], conduit_m, tray_m}` (chỉ hiển thị, không lưu).
  - `summary`: `{cameras, aps, runs, total_cable_m, longest_m, limit_m: 90}`.
  - `warnings`: `[{code, severity: error|warning, message, ref}]`. Mã: `khong_co_duong`, `vuot_90m` (đỏ), `gan_nguong` (vàng từ 80 m), `giao_cat`, `de_nhan`, `thieu_ong_mang`, `thung_qua_dai`.
  - `assumptions`: danh sách chuỗi (giả định của lần tính này).
- `PUT /api/projects/{id}` với `design.cable_runs`, `design.bins`, `design.bom` lưu kết quả. Kiểm tra theo `design.schema.json` (đã mở rộng các trường trên). Schema từ chối trường lạ.

Trạng thái TIA (theo TỔNG có hao hụt, bảo thủ): trên 90 m là đỏ (`vuot_90m`); từ 80 m đến 90 m là vàng (`gan_nguong`). Permanent link ước tính = tổng tuyến. Channel ước tính = tổng + 2 dây nhảy 5 m.

## 13. API xuất kết quả (giai đoạn E, hợp đồng)

Mã nguồn: `backend/app/export/` (model, dxf, xlsx, pdf, plan_geom, storage) và `backend/app/routers/export.py`. Không dùng AI, tất định với cùng đầu vào (trừ ngày lập trên khung tên). Không ghi gì vào dự án. Không ghi nội dung bản vẽ vào log.

- `GET` hoặc `POST /api/projects/{id}/export/dxf?layer_style=space|underscore` (mặc định `space`, giá trị khác 422).
- `GET` hoặc `POST /api/projects/{id}/export/xlsx`.
- `GET` hoặc `POST /api/projects/{id}/export/pdf`.
  - `POST` không có body. Mọi `POST` cần CSRF như các API khác (thiếu hoặc sai token: 403).
  - Trả file nhị phân. `Content-Type`: `image/vnd.dxf`, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, `application/pdf`. `Cache-Control: no-store`.
  - `Content-Disposition: attachment; filename="<ASCII dự phòng>"; filename*=UTF-8''<tên có dấu, mã hóa %>`. Tên có dạng `ELV - <tên dự án> - YYYYMMDD.<đuôi>`, đã bỏ ký tự cấm (`\ / : * ? " < > |` và ký tự điều khiển), tối đa 80 ký tự.
- `GET /api/projects/{id}/export/summary`: `{project_id, generated_at, formats: [{format: dxf|xlsx|pdf, available: bool, reason: string|null}]}`. Tính cáp để phát hiện lỗi không đi được. Không ghi gì.

Lỗi:
- Chưa đăng nhập: 401. Người dùng khác (không phải chủ, không phải admin): 404.
- Không có mặt bằng có phòng: 409 "Chưa có mặt bằng để xuất. Hãy nhập hoặc phân tích bản vẽ trước.".
- Có mặt bằng nhưng chưa có thiết bị đã lưu: 409 "Chưa có thiết bị để xuất. Hãy đề xuất và lưu thiết bị trước.".
- Chưa có rack hoặc tính cáp báo lỗi: 409 với thông báo của cabling (ví dụ "Chưa có rack. Cáp cần điểm kết thúc ở rack.").

Dữ liệu dùng để xuất: mặt bằng và `design.devices` đã lưu của phiên bản hiện tại, kết quả `app.cabling.service.compute_cabling` (gọi lại mỗi lần xuất, áp dụng sửa tay đã lưu trong `design.cable_runs[].manual_fields`). Nếu sau khi lưu thiết bị người dùng đổi mặt bằng mà chưa đề xuất lại, kết quả xuất theo mặt bằng hiện tại.

File tạm: `DATA_DIR/exports/<project_id>/<32 ký tự hex ngẫu nhiên>.<đuôi>`, ghi qua `.tmp` rồi đổi tên. Dọn file cũ hơn `RETENTION_DAYS` mỗi lần có lượt xuất mới (`export/storage.purge_expired`) và mỗi giờ trong tác vụ định kỳ (`services/maintenance.purge_export_files`, an toàn hơn: không theo symlink hay junction, bỏ qua lỗi từng file). Tên trên đĩa không chứa tên dự án.

Nội dung từng định dạng:
- DXF: R2010, `$INSUNITS=4` (mm), mã hóa UTF-8. Layer mặt bằng: `MB-TUONG`, `MB-CUA`, `MB-TEN-PHONG`, `MB-KICH-THUOC`, `MB-CAU-THANG`, `MB-KHUNG`. Layer thiết bị và cáp: `ELV-CAMERA` (đỏ), `ELV-WIFI` (xanh), `ELV-RACK` (tím), `ELV-CAP CAMERA` (đỏ), `ELV-CAP WIFI` (xanh). Không vẽ vùng nhìn camera và vùng phủ wifi. Ký hiệu camera và AP lấy từ `export/symbols.json`. Với `layer_style=underscore`, dấu cách đổi thành gạch dưới (`ELV-CAP_CAMERA`, `ELV-CAP_WIFI`).
- Excel: sheet `Tổng hợp`, `Chi tiết tuyến cáp`, `Xếp thùng`. Công thức trong ô: cột J `=(F+G+H)*(1+I)` (tổng sau hao hụt), cột K `=ROUNDUP(ROUND(J,6),1)` (làm tròn lên 0,1 m, khớp TIA). Tổng và tuyến dài nhất là SUM và MAX trên cột K.
- PDF: A3 ngang. Mỗi tầng một trang mặt bằng, sau đó các trang bảng (số liệu chính, vật tư, tuyến cáp, cảnh báo, ghi chú). Nhà một tầng: 2 trang.

## 14. Rà soát độc lập dữ liệu xuất (hq-data)

Bộ kiểm tra: `backend/tests/test_data_reconcile.py`, `test_data_xlsx.py`, `test_data_dxf.py`, `test_data_schema.py`, `test_data_maintenance.py`. Công thức được viết lại từ `rules.json` (đọc thô) và hình học trong kết quả, không gọi lại hàm của module đang kiểm. Không cần server. Không có LibreOffice trên máy nên công thức Excel được tính bằng `tests/xlsx_formula_eval.py`, không phải Excel thật.

### 14.1 Số liệu kỳ vọng (đối chiếu tay và bằng code độc lập)

| Đại lượng | Nhà ở 1 tầng | Showroom 2 tầng |
|---|---|---|
| Camera (dome + thân) | 7 (4 + 3) | 17 (8 + 9) |
| AP wifi | 5 | 10 |
| Tuyến cáp | 12 | 27 |
| Tổng cáp (sau hao hụt, làm tròn lên 0,1 m mỗi tuyến) | 192,8 m | 526,3 m |
| Tuyến dài nhất | 22,2 m (RUN-AP-02) | 28,6 m (RUN-AP-08) |
| Thùng 305 m (FFD) | 1 thùng, còn 112,2 m | 2 thùng: 304,5 m (còn 0,5 m) và 221,8 m (còn 83,2 m) |
| NVR | 7 x 1,2 = 8,4, làm tròn lên 9 kênh, bậc 16 kênh, 1 đầu | 17 x 1,2 = 20,4, làm tròn lên 21 kênh, bậc 32 kênh, 1 đầu |
| Ổ cứng (30 ngày, 4 Mbps) | 9,072 TB (8,251 TiB), 1 ổ 10 TB | 22,032 TB (20,038 TiB), 2 ổ 12 TB |
| PoE | 168 W, 201,6 W có dự phòng 20% | 381 W, 457,2 W có dự phòng 20% |
| Switch PoE | 16 cổng (13 x 1,2 = 15,6, làm tròn lên 16) | 48 cổng (28 x 1,2 = 33,6, làm tròn lên 34, cỡ 48) |
| Tủ rack | 7U cần, tủ 9U | 8U cần, tủ 9U |
| RJ45 / dây nhảy | 29 / 12 | 65 / 27 |
| Ống PVC / kẹp / hộp nối | 22 cây / 71 / 2 (56,7 m đi ống) | 73 cây / 240 / 7 (191,8 m đi ống) |

Công thức kiểm tra (đối chiếu với `rules.json`): NVR `làm tròn lên (camera x 1,2)` lên bậc 4/8/16/32. Ổ cứng `camera x 4 Mbps x 86 400 s x ngày / 8 / 1e6` TB thập phân, TiB = TB x 0,9095. Tuyến `(ngang + đứng + dự phòng) x 1,10`, làm tròn lên 0,1 m, dự phòng 3 000 + 500 mm. Đứng = xuống thiết bị (300 mm dome và AP, 600 mm thân) + (trần 3 000 - rack 1 800) + chênh cao tầng 3 600 mm (tuyến qua tầng 2 của showroom). Ống: `làm tròn lên (m x 1,1 / 2,9)`, kẹp `làm tròn lên (m / 0,8)`, hộp nối `làm tròn lên (m / 30)`.

Kết luận: mọi đại lượng trên khớp giữa công thức độc lập, API cabling và file Excel, cho cả hai mẫu. Không tìm thấy lệch số học nào trong tính toán. Các điểm dưới đây là lệch về mô hình hoặc lỗi nhãn, không phải lỗi tính.

### 14.2 Điểm lệch và ghi nhận

1. **Đoạn đổi tầng bị bỏ qua khi tính ngang (đã đo, chưa sửa).** Quy tắc hiện tại (`backend/app/cabling/routes.py`, hàm `polyline_length_mm`, dòng 220 đến 226) không cộng độ dài mặt bằng giữa điểm đi lên và điểm đi xuống của cầu thang hay trục. Showroom có 12 lần qua tầng, tổng 1 376,8 mm (0,03 đến 0,21 m mỗi tuyến). Sau hao hụt, tổng cáp thiếu khoảng 1,5 m (0,3%). Nhà ở không có tuyến qua tầng. Đề xuất: cộng đoạn này vào ngang, hoặc đặt cầu thang và trục đồng vị trên hai tầng để đoạn đó bằng 0. Được kiểm tra bằng `test_doan_doi_tang_bi_bo_qua_dung_nhu_da_ghi_nhan`.
2. **Dọn file xuất có thể xóa ra ngoài thư mục exports (cần sửa ở agent export).** `backend/app/export/storage.py`, hàm `purge_expired` (khoảng dòng 61 đến 67): `folder.is_dir()` và `entry.is_file()` theo symlink, nên nếu thư mục con `exports/<id>` là symlink tới thư mục khác thì các file cũ ở đó bị xóa. Đã làm an toàn trong `services/maintenance.purge_export_files` (không theo symlink hay junction), và tác vụ mỗi giờ đã gọi hàm này. Đề xuất: thay thân hàm `purge_expired` bằng cùng logic, hoặc để nó gọi `purge_export_files`. Test: `test_data_maintenance.py`.
3. **Ghi chú bitrate trong Excel sai nguồn (cần sửa ở agent export).** `backend/app/export/xlsx.py`, sheet Tổng hợp, dòng "Bitrate mỗi camera": ghi "Giả định, rules.json", nhưng `rules.json` ghi `assumed: false`, nguồn "Yêu cầu dự án (brief)". Test `test_ghi_chu_bitrate_khop_rules` là strict xfail, sẽ báo khi sửa xong.
4. **Dùng chung tham số dự phòng RJ45 cho số cổng switch (ghi nhận).** `backend/app/cabling/bom.py`, hàm `switch_plan`, dùng `rj45_spare_pct` (20%). Công thức ghi rõ trong dòng vật tư nên không sai số, nhưng `rules.json` không có tham số riêng cho switch. Nên tách thành `switch_spare_pct`.
5. **Dữ liệu lặp trong thiết kế lưu (ghi nhận, không ảnh hưởng giới hạn).** Mỗi tuyến lưu cả `polyline_mm` và `polyline` (cùng đường đi), khoảng 10 đến 12% dung lượng thiết kế. Có thể bỏ `polyline` khi lưu và tái tạo khi đọc.
6. **Mô tả schema sai, đã sửa.** `design.schema.json`: `total_mm` ghi "trước hao hụt" nhưng giá trị đã sau hao hụt. Đã sửa. Mô tả `polyline_mm` đã ghi đúng quy tắc đoạn đổi tầng (mục 14.2.1).
7. **Ống trục hạ tầng chưa tính lại độc lập.** `infrastructure.conduit_m` lấy từ `backend/app/cabling/tia.py`. Bộ kiểm tra chỉ kiểm tra phần đứng cộng với giá trị đó, chưa tính lại từng đoạn trục.

### 14.3 Excel

- Sheet: `Tổng hợp`, `Chi tiết tuyến cáp`, `Xếp thùng`. Tên có dấu đúng (NFC), đều dưới 31 ký tự.
- In A4 ngang, vừa chiều rộng, lặp dòng tiêu đề bảng.
- Công thức: cột J, K và dòng tổng không có tham chiếu sai dòng, không có `#REF!`, `#NAME?`, `#DIV/0!`, `#VALUE!`. Tăng cột G (đứng) của tuyến 1 thêm 10 m thì K tăng đúng 11 m và tổng cộng cùng tăng. Tăng G thêm 80 m thì kết luận TIA đổi sang "VƯỢT giới hạn".
- Ô nhập là cột F, G, H, I (số). Ô công thức là J, K, các ô tổng và tổng hợp.
- Mọi vật tư `assumed` và mọi giả định của cáp đều có dòng ghi chú trong Tổng hợp.

### 14.4 DXF

- `$INSUNITS = 4`. Audit (ezdxf, đọc lại trong `python -I`) không có lỗi, không có sửa.
- Đủ 5 layer ELV. Số khối camera, AP và rack, số polyline cáp (theo đoạn tầng) khớp dữ liệu. DXF không có vòng phủ wifi và vùng nhìn.
- Tọa độ khối và đỉnh polyline cáp khớp mặt bằng đã dịch tầng, sai số 0. Tầng 2 dịch đúng: rộng tầng lớn nhất cộng 3 000 mm.
- Chuỗi tiếng Việt trong TEXT và MTEXT ở dạng NFC, có đủ tên phòng, diện tích (dấu phẩy thập phân), tên tầng và dòng khung tên.
- Rủi ro tên layer có dấu cách (`ELV-CAP CAMERA`): AutoCAD chấp nhận tên có dấu cách, nhưng lệnh gõ tay hoặc script (`-LAYER`, SCR, LISP) có thể cần đặt tên trong ngoặc kép. Chưa mở bằng AutoCAD thật. Có tùy chọn `layer_style=underscore` (`ELV-CAP_CAMERA`) làm phương án dự phòng, và test đã kiểm tra tùy chọn này.

### 14.5 Kích thước dữ liệu và giới hạn body

- Body PUT (thiết kế và mặt bằng, JSON gọn): nhà ở 31 KB (1,5% của 2 MB), showroom 68 KB (3,2%).
- Mật độ khoảng 1,5 KB mỗi tuyến. Mật độ này cho phép khoảng 1 300 tuyến trong 2 MB, trong khi schema cho tối đa 500 thiết bị. Đủ chỗ với quy mô hiện tại.
- Lưu phiên bản: mỗi phiên bản giữ cả mặt bằng và thiết kế, showroom khoảng 70 KB mỗi phiên bản, tối đa 50 phiên bản mỗi dự án (khoảng 3,5 MB).
- Test `test_body_luu_mau_nho_hon_25_phan_tram_gioi_han_2mb` báo khi dữ liệu mẫu vượt 25% giới hạn.

### 14.6 Schema

- `design.schema.json`: mọi mảng có `maxItems` (cable_runs 500, bins 500, polyline_mm 2 000, cut_runs và runs 500, bom items 200, assumedFields 50, manual_fields 3, outdoor_observe_areas 50). Mục `bom` có cấu trúc tối thiểu (`items`). Các mục khác của bom để tự do.
- `rules.json` khớp `rules.schema.json`. Mọi tham số có nguồn và cờ `assumed` nhất quán (nguồn chứa "giả định" thì `assumed: true`).
- `samples/*.design.json` hợp lệ với schema và giống hệt kết quả `samples/make_designs.py` (test so sánh toàn bộ dữ liệu). Nếu thuật toán đổi, phải chạy lại script.

### 14.7 Chưa kiểm chứng

- Chưa mở file Excel bằng Excel hoặc LibreOffice thật. Công thức được tính bằng bộ đánh giá nhỏ trong `backend/tests/xlsx_formula_eval.py`.
- Chưa mở DXF bằng AutoCAD thật, chỉ đọc lại bằng ezdxf.
- Chưa đo trên mặt bằng lớn hơn showroom, và chưa đo bản PDF.
