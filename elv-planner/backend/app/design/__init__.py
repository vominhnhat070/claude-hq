"""Thuật toán bố trí thiết bị ELV theo quy tắc (không dùng AI).

- geometry.py: hình học thuần (đa giác, tường, quạt FOV, đường nhìn).
- cameras.py, wifi.py, rack.py: bố trí từng loại thiết bị.
- proposal.py: ghép thành phương án và kiểm tra ràng buộc (dùng cho API proposal và PUT design).

Mọi ngưỡng lấy từ app/config/rules.json. Kết quả tất định: cùng đầu vào thì cùng kết quả.
"""
