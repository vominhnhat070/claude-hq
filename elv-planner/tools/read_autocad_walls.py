"""Đọc tường AEC (AecDbWall) từ bản vẽ đang mở trong AutoCAD và ghi ra JSON khung bao (mm, tọa độ thật).

Chỉ đọc: không bung block, không sửa, không lưu bản vẽ. Cần Windows, AutoCAD đang mở bản vẽ, và pywin32.

Cách dùng:  python read_autocad_walls.py walls.json
Sau đó phân tích DXF kèm khung tường:  analyze_dxf(path, wall_boxes=json["walls"])

Lý do tồn tại: DXF không ghi đối tượng AecDbWall nên bộ đọc DXF không thấy các tường này. Mỗi tường chỉ lộ ra khung bao,
nên tường ngang/đứng cho đúng hình chữ nhật, còn tường xiên/cong cho khung phình ra (bộ làm sạch sẽ loại khung quá dày).
"""

from __future__ import annotations

import json
import math
import sys
import time


def retry(fn, tries: int = 30):
    """AutoCAD hay từ chối lệnh COM khi đang bận (RPC_E_CALL_REJECTED): thử lại vài lần."""
    last = None
    for _ in range(tries):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - lỗi COM đủ loại
            last = exc
            time.sleep(0.6)
    raise last


def main(out_path: str) -> int:
    import win32com.client as wc  # chỉ cần khi chạy công cụ này

    acad = retry(lambda: wc.GetActiveObject("AutoCAD.Application"))
    doc = retry(lambda: acad.ActiveDocument)
    msp = retry(lambda: doc.ModelSpace)
    blocks = retry(lambda: doc.Blocks)
    walls: list[list[float]] = []
    approx = 0
    inserts = 0
    for i in range(retry(lambda: msp.Count)):
        ent = retry(lambda i=i: msp.Item(i), 5)
        if ent.ObjectName != "AcDbBlockReference":
            continue
        block = retry(lambda ent=ent: blocks.Item(ent.EffectiveName), 5)
        local = []
        for k in range(retry(lambda block=block: block.Count)):
            obj = retry(lambda block=block, k=k: block.Item(k), 5)
            if obj.ObjectName == "AecDbWall":
                lo, hi = obj.GetBoundingBox()
                local.append((lo[0], lo[1], hi[0], hi[1]))
        if not local:
            continue
        inserts += 1
        ip, sx, sy, rot = ent.InsertionPoint, ent.XScaleFactor, ent.YScaleFactor, ent.Rotation
        cos, sin = math.cos(rot), math.sin(rot)
        if abs(math.sin(2 * rot)) > 1e-6:
            approx += len(local)  # xoay không phải bội số 90 độ: khung bao của khung bao bị phình ra
        for x0, y0, x1, y1 in local:
            pts = [(ip[0] + x * sx * cos - y * sy * sin, ip[1] + x * sx * sin + y * sy * cos)
                   for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            walls.append([min(p[0] for p in pts), min(p[1] for p in pts),
                          max(p[0] for p in pts), max(p[1] for p in pts)])
    result = {"drawing": retry(lambda: doc.Name), "source": "AecDbWall", "block_inserts": inserts,
              "approximate_boxes": approx, "walls": walls}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh)
    print(f"{result['drawing']}: {len(walls)} khung tường từ {inserts} block (xấp xỉ: {approx}) -> {out_path}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
