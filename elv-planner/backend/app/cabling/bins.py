"""Xếp tuyến vào thùng cáp 305 m: first-fit giảm dần (FFD). Không nối cáp giữa các tuyến.

Chiều dài tính theo m làm tròn 0,1 m (số nguyên phần mười) để so sánh chính xác.
"""

from __future__ import annotations

from app.validation import RULES

BIN_M = float(RULES["cable"]["bin_length_m"]["value"])


class CableTooLong(ValueError):
    """Một tuyến dài hơn cả thùng, không thể đóng thùng. Báo rõ mã tuyến."""

    def __init__(self, run_id: str, length_m: float, bin_m: float) -> None:
        self.run_id = run_id
        super().__init__(
            f"Tuyến '{run_id}' dài {length_m:.1f} m, vượt chiều dài thùng cáp {bin_m:g} m. Hãy tách tuyến hoặc đổi thùng."
        )


def _tenths(length_m: float) -> int:
    return int(round(float(length_m) * 10))


def pack_bins(runs: list[tuple[str, float]], bin_m: float = BIN_M) -> dict:
    """Xếp các (mã tuyến, chiều dài m). Trả về các thùng theo thứ tự tạo, tổng số thùng và phần dư."""
    cap = _tenths(bin_m)
    items = []
    for run_id, length in runs:
        t = _tenths(length)
        if t > cap:
            raise CableTooLong(run_id, float(length), bin_m)
        items.append((run_id, t, float(length)))
    # Giảm dần theo chiều dài, cùng chiều dài thì theo mã để kết quả tất định.
    items.sort(key=lambda it: (-it[1], it[0]))

    bins_used: list[dict] = []   # {"used": tenths, "runs": [...]}
    for run_id, t, length in items:
        for b in bins_used:
            if b["used"] + t <= cap:
                b["runs"].append({"run_id": run_id, "length_m": length, "offset_m": b["used"] / 10.0})
                b["used"] += t
                break
        else:
            bins_used.append({"used": t, "runs": [{"run_id": run_id, "length_m": length, "offset_m": 0.0}]})
            bins_used[-1]["used"] = t

    out_bins = []
    for index, b in enumerate(bins_used, start=1):
        out_bins.append({
            "index": index,
            "remaining_m": round((cap - b["used"]) / 10.0, 1),
            "runs": b["runs"],
        })
    leftover = round(sum(b["remaining_m"] for b in out_bins), 1)
    return {"bins": out_bins, "count": len(out_bins), "leftover_m": leftover}
