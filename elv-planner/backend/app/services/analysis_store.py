"""Kết quả phân tích lưu trên máy chủ (cột projects.analysis_json).

Hình dạng lưu:
  {file_id, file_name, source, mm_per_px, scale_assumed, warnings: [{id, code, message, severity, ref,
   confirmed}], analyzed_at}
Mỗi cảnh báo có id w1, w2, ... do máy chủ gán lúc lưu. Người dùng chỉ đổi được `confirmed` (qua
confirmed_ids) và `mm_per_px` (khi hiệu chỉnh tỉ lệ). Không có trường nào khác được ghi.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone

from app.analysis.limits import cap_warnings
from app.errors import AppError

UNKNOWN_WARNING_MSG = "Có cảnh báo không thuộc lần phân tích này. Tải lại trang rồi thử lại."


def build_stored(result: dict, file_id: str, file_name: str, analyzed_at: datetime | None = None) -> dict:
    """Dựng bản lưu từ kết quả phân tích. Gán id cảnh báo theo thứ tự."""
    scale = result.get("scale") or {}
    when = analyzed_at or datetime.now(timezone.utc)
    warnings = []
    for index, item in enumerate(cap_warnings(list(result.get("warnings") or [])), start=1):
        warnings.append({
            "id": f"w{index}",
            "code": str(item.get("code", ""))[:64],
            "message": str(item.get("message", ""))[:500],
            "severity": item.get("severity") if item.get("severity") in ("info", "warning", "error") else "warning",
            "ref": item.get("ref") if isinstance(item.get("ref"), str) else None,
            "confirmed": False,
        })
    mm_per_px = scale.get("mm_per_px")
    stored_extra = {"elv_layout": result["elv_layout"]} if isinstance(result.get("elv_layout"), dict) else {}
    return {
        **stored_extra,
        "file_id": file_id,
        "file_name": file_name[:200],
        "source": result["source"],
        "mm_per_px": float(mm_per_px) if isinstance(mm_per_px, (int, float)) else None,
        "scale_assumed": bool(scale.get("assumed", False)),
        "warnings": warnings,
        "analyzed_at": when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def apply_patch(stored: dict, confirmed_ids: list[str] | None, mm_per_px: float | None) -> dict:
    """Trả về bản lưu mới (không sửa bản cũ). Ném 422 nếu id cảnh báo không thuộc lần phân tích."""
    new = copy.deepcopy(stored)
    if confirmed_ids is not None:
        wanted = set(confirmed_ids)
        known = {w["id"] for w in new["warnings"]}
        if not wanted <= known:
            raise AppError(422, UNKNOWN_WARNING_MSG)
        for warning in new["warnings"]:
            warning["confirmed"] = warning["id"] in wanted
    if mm_per_px is not None:
        new["mm_per_px"] = float(mm_per_px)
    return new
