"""Bộ tính công thức Excel tối thiểu, chỉ dùng trong test (không nằm trong requirements chạy).

Hỗ trợ đúng tập công thức mà app.export.xlsx sinh ra: + - * / ^, so sánh, số, chuỗi, tham chiếu ô
(có tên sheet, có $), vùng A1:B2, và các hàm SUM, MAX, MIN, ROUND, ROUNDUP, IF, COUNTA, SUMIF, COUNTIF.
Mục đích: tính lại công thức đã ghi và so với giá trị app tính. Không thay thế Excel thật.
"""

from __future__ import annotations

import math
import re

from openpyxl.utils import column_index_from_string, get_column_letter

_TOKEN = re.compile(
    r"""\s*(?:
    (?P<num>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|
    (?P<str>"(?:[^"]|"")*")|
    (?P<ref>(?:'(?:[^']|'')+'!|[A-Za-zÀ-ỹ_][\wÀ-ỹ .]*!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)|
    (?P<func>[A-Z][A-Z0-9.]*)\s*\(|
    (?P<op><>|<=|>=|[-+*/^(),=<>&:])
    )""",
    re.VERBOSE,
)


class FormulaError(ValueError):
    pass


def _tokens(text: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    text = text.strip()
    if text.startswith("="):
        text = text[1:]
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            if text[pos:].strip() == "":
                break
            raise FormulaError(f"Không đọc được công thức tại: {text[pos:]!r}")
        pos = m.end()
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
    return out


class Evaluator:
    """Tính giá trị ô trong một workbook openpyxl (đọc công thức, tính đệ quy)."""

    def __init__(self, workbook, default_sheet: str):
        self.wb = workbook
        self.default_sheet = default_sheet
        self._cache: dict[tuple[str, str], object] = {}

    def value(self, sheet: str, coord: str):
        key = (sheet, coord)
        if key in self._cache:
            return self._cache[key]
        raw = self.wb[sheet][coord].value
        if isinstance(raw, str) and raw.startswith("="):
            result = self.evaluate(raw, sheet)
        else:
            result = raw
        self._cache[key] = result
        return result

    def evaluate(self, formula: str, sheet: str | None = None):
        parser = _Parser(_tokens(formula), self, sheet or self.default_sheet)
        result = parser.parse()
        if parser.pos != len(parser.tokens):
            raise FormulaError(f"Thừa ký tự trong công thức: {formula}")
        return result


class _Parser:
    def __init__(self, tokens, ev: Evaluator, sheet: str):
        self.tokens = tokens
        self.pos = 0
        self.ev = ev
        self.sheet = sheet

    def _peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else (None, None)

    def _take(self):
        tok = self._peek()
        self.pos += 1
        return tok

    def parse(self):
        return self._comparison()

    def _comparison(self):
        left = self._concat()
        while self._peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self._take()[1]
            right = self._concat()
            left = {"=": left == right, "<>": left != right, "<": left < right, ">": left > right,
                    "<=": left <= right, ">=": left >= right}[op]
        return left

    def _concat(self):
        left = self._additive()
        while self._peek()[1] == "&":
            self._take()
            left = f"{left}{self._additive()}"
        return left

    def _additive(self):
        left = self._term()
        while self._peek()[1] in ("+", "-"):
            op = self._take()[1]
            right = self._term()
            left = left + right if op == "+" else left - right
        return left

    def _term(self):
        left = self._power()
        while self._peek()[1] in ("*", "/"):
            op = self._take()[1]
            right = self._power()
            left = left * right if op == "*" else left / right
        return left

    def _power(self):
        base = self._unary()
        while self._peek()[1] == "^":
            self._take()
            base = base ** self._unary()
        return base

    def _unary(self):
        if self._peek()[1] == "-":
            self._take()
            return -self._unary()
        if self._peek()[1] == "+":
            self._take()
            return self._unary()
        return self._primary()

    def _primary(self):
        kind, text = self._take()
        if kind == "num":
            return float(text)
        if kind == "str":
            return text[1:-1].replace('""', '"')
        if kind == "ref":
            return self._reference(text)
        if kind == "func":
            return self._call(text)
        if kind == "op" and text == "(":
            value = self._comparison()
            if self._take()[1] != ")":
                raise FormulaError("Thiếu dấu ')'")
            return value
        raise FormulaError(f"Token không hợp lệ: {text!r}")

    def _reference(self, text: str):
        sheet = self.sheet
        if "!" in text:
            sheet_part, text = text.rsplit("!", 1)
            sheet = sheet_part.strip("'").replace("''", "'")
        if ":" in text:
            first, last = text.replace("$", "").split(":")
            return self._range_values(sheet, first, last)
        return self.ev.value(sheet, text.replace("$", ""))

    def _range_values(self, sheet: str, first: str, last: str) -> list:
        c1, r1 = _split(first)
        c2, r2 = _split(last)
        values = []
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                values.append(self.ev.value(sheet, f"{get_column_letter(c)}{r}"))
        return values

    def _call(self, name: str):
        args = []
        if self._peek()[1] == ")":
            self._take()
        else:
            while True:
                args.append(self._arg())
                kind, text = self._take()
                if text == ")":
                    break
                if text != ",":
                    raise FormulaError(f"Thiếu ',' hoặc ')' trong {name}")
        return _apply(name, args)

    def _arg(self):
        """Đối số: vùng thì giữ nguyên danh sách; biểu thức thì tính giá trị."""
        start = self.pos
        kind, text = self._peek()
        if kind == "ref" and ":" in text:
            self._take()
            return self._reference(text)
        self.pos = start
        return self._comparison()


def _split(coord: str) -> tuple[int, int]:
    m = re.fullmatch(r"([A-Z]+)(\d+)", coord.replace("$", ""))
    if not m:
        raise FormulaError(f"Ô không hợp lệ: {coord}")
    return column_index_from_string(m.group(1)), int(m.group(2))


def _numbers(args) -> list[float]:
    out = []
    for a in args:
        if isinstance(a, list):
            out += [float(v) for v in a if isinstance(v, (int, float)) and not isinstance(v, bool)]
        elif isinstance(a, (int, float)) and not isinstance(a, bool):
            out.append(float(a))
    return out


def _round_up(x: float, digits: int) -> float:
    factor = 10 ** digits
    return math.ceil(round(x * factor, 9)) / factor if x >= 0 else -math.floor(round(-x * factor, 9)) / factor


def _apply(name: str, args: list):
    if name == "SUM":
        return sum(_numbers(args))
    if name == "MAX":
        nums = _numbers(args)
        return max(nums) if nums else 0.0
    if name == "MIN":
        nums = _numbers(args)
        return min(nums) if nums else 0.0
    if name == "ROUND":
        return round(args[0], int(args[1]))
    if name == "ROUNDUP":
        return _round_up(args[0], int(args[1]))
    if name == "IF":
        return args[1] if args[0] else (args[2] if len(args) > 2 else False)
    if name == "COUNTA":
        count = 0
        for a in args:
            vals = a if isinstance(a, list) else [a]
            count += sum(1 for v in vals if v not in (None, ""))
        return float(count)
    if name == "COUNTIF":
        rng, crit = args
        return float(sum(1 for v in rng if v == crit))
    if name == "SUMIF":
        rng, crit, sum_rng = args
        return float(sum(float(s) for v, s in zip(rng, sum_rng) if v == crit and isinstance(s, (int, float))))
    raise FormulaError(f"Hàm chưa hỗ trợ trong bộ kiểm tra: {name}")
