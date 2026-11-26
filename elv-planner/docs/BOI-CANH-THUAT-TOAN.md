# Bối cảnh thuật toán ELV Planner

Tóm tắt từ phiên làm việc thủ công trên AutoCAD (tháng 11/2026): đặt camera, wifi, đi dây và bóc vật tư cho 2 công trình thật. Đây là "đáp án mẫu" để đối chiếu khi viết hoặc kiểm thử thuật toán của web. Đọc file này khi làm việc với `backend/app/design/`, `backend/app/cabling/`, `backend/app/analysis/vision.py`.

## 1. Quy trình chuẩn (đã kiểm chứng bằng tay)

1. **Đọc bản vẽ.** DXF: đọc tường, cửa (block), tên phòng, INSUNITS. Ảnh/PDF: tìm lưới trục (bóng tròn 1, 2, 3 / A, B, C) và chuỗi kích thước trục, tỉ lệ = mm / pixel (trung bình nhiều đoạn, kiểm tra tổng các đoạn = kích thước tổng). Gốc (0,0) tại giao trục đầu tiên, bắt dính tọa độ về trục khi lệch dưới khoảng 50 mm.
2. **Phân loại phòng:** riêng tư (ngủ, WC, thay đồ: cấm camera), chung, tài sản (kho, thu ngân, trưng bày: bắt buộc camera), ngoài trời.
3. **Camera:** mỗi cửa vào chính/phụ 1 camera; dome ở góc phòng (lùi khỏi góc), quay chéo khoảng 45° về cửa hoặc tâm phòng, góc nhìn 100°, nhận diện 6–8 m; camera thân ngoài trời ở hiên, cổng, cửa sau, quay ra ngoài, góc nhìn 90°.
4. **Wifi:** số AP = max(diện tích / 100–150 m², người dùng / 25–30); phòng kín có người (họp, làm việc) mỗi phòng 1 AP; AP gắn trần ở tâm khu phủ, cách nhau 10–15 m.
5. **Đầu node mạng (ổ RJ45 âm tường):** theo chỗ dùng: bàn làm việc 1–2 node, thu ngân 2–3, TV/màn hình/máy chiếu 1, máy in/chấm công 1. Cao 0,3–0,4 m (bàn) hoặc 1,2–1,5 m (TV, chấm công). Cộng khoảng 20% cổng dự phòng.
6. **Tủ rack:** kho, hốc kỹ thuật, gầm cầu thang hoặc hốc tủ, gần trọng tâm thiết bị. Nhiều tầng: gần trục đứng.
7. **Trình bày phương án** (mã, loại, phòng, vị trí, hướng, lý do) để người dùng duyệt trước khi vẽ.
8. **Đi dây:** hình sao, mỗi thiết bị 1 sợi Cat6 riêng về rack. Trục chính trên trần dọc hành lang (máng 50×50 ở công trình lớn, ống D25 ở nhà ở), nhánh vuông góc tới thiết bị, nhiều tầng nối bằng trục đứng. Dijkstra từ rack. Làn song song không cắt nhau: tuyến ở làn thấp hơn rẽ xuống rack ở vị trí xa hơn. Dây không đè tên phòng, ký hiệu, cao độ.
9. **Chiều dài tuyến** = (đi ngang + lên/xuống + dự phòng) × 1,10.
   - Lên/xuống: dome/AP 0,3 m; camera thân 0,6 m; node = trần − cao ổ; cộng (trần − cao rack); cộng chiều cao tầng nếu qua trục đứng.
   - Dự phòng: 3 m tại rack + 0,5 m tại thiết bị.
10. **Kiểm tra:** mỗi tuyến ≤ 90 m (TIA-568); cách cáp điện ≥ 200 mm (600 mm điện 3 pha); ống ≤ 40% lấp đầy, máng ≤ 50% (nên khoảng 25% lúc lắp mới).
11. **Xếp thùng 305 m:** First-Fit Decreasing, không nối cáp.
12. **Vật tư:** NVR (camera × 1,2, làm tròn 4/8/16/32), ổ cứng (camera × 4 Mbps × 86400 × số ngày / 8), switch PoE (camera + AP, công suất PoE), switch thường cho node, RJ45 (2/tuyến + 20%), keystone + mặt ổ (1/node), patch panel (tuyến / 24), patch cord, ống PVC cây 2,9 m (+10%), kẹp mỗi 0,8 m, hộp nối, ruột gà ngoài trời, tủ rack theo số U.
13. **Excel 2 sheet:** "Tổng hợp" (số liệu chính, thiết bị, vật tư, ghi chú và giả định) và "Chi tiết tuyến cáp" (cột tổng bằng công thức).

## 2. Số liệu kiểm chứng (dùng làm test đối chiếu)

### Nhà ở 1 tầng (ảnh mẫu, 18,92 × 8,51 m)
- Trục dọc 1–5: 0 / 6000 / 12200 / 17200 / 18700; trục ngang A1–C: 0 / 5040 / 8290. Tỉ lệ ảnh khoảng 44 mm/pixel.
- Phòng: PN1 14,5 m², PN2 14,6 m², PN3 12,2 m², bếp + ăn 28,0 m², khách + thờ 36,5 m², WC1 4,5, WC2 3,7, WC3 3,2, WC4, hiên.
- Giả định: trần 3,0 m, rack treo 1,8 m ở hốc tủ rượu, lưu 30 ngày.
- Thiết bị: 4 camera (C01 thân hiên, C02 thân cửa sau, C03 dome góc khách, C04 dome góc bếp), 2 AP (AP1 đầu hành lang phía khách, AP2 trần bếp).
- Cáp: 6 tuyến, tổng **87,3 m**, dài nhất **20,4 m** (C01). Từng tuyến (m): C04 14,0; AP2 9,9; C02 12,7; C03 16,7; C01 20,4; AP1 13,6.
- Vật tư: 1 thùng Cat6, 15 RJ45, 8 patch cord, ống D20 khoảng 43,7 m → 16 cây, 55 kẹp, NVR 8 kênh, HDD 6 TB, switch PoE 8 cổng, rack 6U.

### Showroom VinFast 2 tầng (DWG, đơn vị mm)
- Tầng 1 FFL +0,25; tầng 2 FFL +3,80; trần 3,0 m; trục đứng 3,55 m; rack trong kho tầng 2.
- Thiết bị theo bản vẽ gốc: **18 camera** (2 thân + 16 dome), **11 wifi**, 24 node.
- Cáp: **53 tuyến**, tổng **1.322,9 m**, dài nhất **40,7 m**, 0 tuyến vượt 90 m.
- Xếp thùng: ước nhanh 8 thùng → FFD **5 thùng**.
- Vật tư: RJ45 32 (ước theo nhóm), keystone/mặt ổ 24, patch panel 3, cổng PoE 35 (khoảng 420 W), cổng switch 29, máng 50×50 115,6 m (49 cây), ống 193,8 m (67 cây), kẹp 243, rack 27U, NVR 18 kênh, HDD 24 TB.
- Bài học: tuyến C06, C09 đi cắt qua khu cầu thang (cần phạt đường qua cầu thang); block camera thân bị lệch base point (đọc vị trí theo nhãn); đoạn máng sát rack nên dùng 100×50 để lấp đầy ban đầu khoảng 25%.

## 3. Đối chiếu với code hiện có

| Bước | File | Tình trạng |
|---|---|---|
| Đọc DXF/DWG, đơn vị | `analysis/dxf_reader.py`, `converters.py`, `units.py` | Có |
| Đọc ảnh/PDF bằng Claude, tỉ lệ | `analysis/vision.py`, `units.py` | Có; **chưa có bắt dính lưới trục** |
| Phân loại phòng | `analysis/room_types.py` | Có |
| Camera, % phủ | `design/cameras.py`, `geometry.py` | Có |
| Wifi, suy hao tường | `design/wifi.py` | Có |
| Rack | `design/rack.py` | Có |
| **Đầu node mạng** | — | **Chưa có** (`DEVICE_TYPES` chưa có `data_outlet`) |
| Đồ thị Hanan + Dijkstra + phạt tường/nhãn | `cabling/graph.py` | Có; **chưa ưu tiên trục hành lang** |
| Làn dây, giao cắt, đè nhãn | `cabling/routes.py` | Có |
| Chiều dài tuyến | `cabling/lengths.py` | Có |
| TIA 90 m, ống/máng, cách điện | `cabling/tia.py` | Có |
| Xếp thùng FFD | `cabling/bins.py` | Có |
| Vật tư | `cabling/bom.py` | Có; **chưa có keystone, mặt ổ, switch thường cho node** |
| Xuất DXF / Excel / PDF | `export/*.py` | Có |
| Ngưỡng cấu hình | `config/rules.json` | Có |

## 4. Việc còn lại (chưa làm, chờ người dùng đồng ý)

1. **Đầu node** (`data_outlet`):
   - Thêm khối `data_outlet` vào `rules.json` (số node theo loại phòng, `mount_mm`, khoảng tránh cửa 600 mm, lùi tường 50 mm).
   - File mới `design/outlets.py`: rải đều n điểm theo chu vi phòng, đẩy vào trong theo pháp tuyến, bỏ điểm gần cửa.
   - Sửa `context.DEVICE_TYPES`, `proposal` (prefix `NODE-`, đếm, chép `mount_mm`).
   - Sửa `lengths.run_lengths`: node có đoạn xuống = trần − cao ổ.
   - Sửa `routes.run_color`, `bom` (keystone, mặt ổ, switch thường), `design.schema.json`, layer `ELV-NODE` trong `export/dxf.py`.
   - Frontend: ký hiệu ổ mạng.
   - Test: `test_design_outlets.py`, bổ sung `test_cabling_lengths.py`.
2. **Ưu tiên hành lang:** trong `graph._connect`, nhân chi phí cạnh nằm trong phòng `hanh_lang` với hệ số khoảng 0,7 (cấu hình `cable.trunk_cost_factor`, `cable.trunk_room_types`). Chiều dài vật tư vẫn tính theo độ dài thật. Cân nhắc thêm phạt khi đi qua `cau_thang`.
3. **Bắt dính trục** trong `vision.py`: prompt đọc thêm bóng trục và chuỗi kích thước trục; hàm `snap_to_axes(points, axes_x, axes_y, tol_mm=50, round_mm=10)` kéo điểm lệch dưới 50 mm về trục, còn lại làm tròn 10 mm.
4. **Test đối chiếu:** dùng số liệu mục 2 (nhà 1 tầng) làm test hồi quy: 4 camera, 2 AP, tổng cáp khoảng 87 m (±15%), tuyến dài nhất < 90 m, 1 thùng cáp.
