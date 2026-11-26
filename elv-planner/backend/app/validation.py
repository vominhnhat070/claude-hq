"""Kiểm tra mặt bằng, thiết kế và biểu mẫu theo JSON Schema (draft 2020-12).

Lỗi trả về cho người dùng bằng tiếng Việt, kèm đường dẫn trường. Không đưa nội dung bản vẽ vào
thông báo lỗi.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError

from app.errors import AppError

BACKEND_DIR = Path(__file__).resolve().parents[1]
SCHEMA_DIR = BACKEND_DIR / "app" / "schemas"
RULES_PATH = BACKEND_DIR / "app" / "config" / "rules.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


PLAN_SCHEMA = _load(SCHEMA_DIR / "plan.schema.json")
DESIGN_SCHEMA = _load(SCHEMA_DIR / "design.schema.json")
RULES = _load(RULES_PATH)
RULES_VERSION: str = RULES["version"]

for _schema in (PLAN_SCHEMA, DESIGN_SCHEMA):
    Draft202012Validator.check_schema(_schema)

_PLAN_VALIDATOR = Draft202012Validator(PLAN_SCHEMA)
_DESIGN_VALIDATOR = Draft202012Validator(DESIGN_SCHEMA)
# Chỉ kiểm tra trường form_inputs của thiết kế, không bắt buộc các trường khác.
_FORM_VALIDATOR = Draft202012Validator({**DESIGN_SCHEMA, "required": ["form_inputs"]})

KEYWORD_VI = {
    "type": "sai kiểu dữ liệu",
    "enum": "giá trị không nằm trong danh sách cho phép",
    "const": "giá trị không đúng",
    "additionalProperties": "có trường không được phép",
    "minimum": "nhỏ hơn mức tối thiểu",
    "maximum": "lớn hơn mức tối đa",
    "exclusiveMinimum": "phải lớn hơn 0",
    "minItems": "thiếu phần tử",
    "maxItems": "quá nhiều phần tử",
    "minLength": "chuỗi quá ngắn",
    "maxLength": "chuỗi quá dài",
    "pattern": "sai định dạng mã",
    "uniqueItems": "có phần tử trùng lặp",
    "prefixItems": "sai số lượng tọa độ",
    "items": "có phần tử sai",
}


def _path(error: SchemaError) -> str:
    parts = [str(part) for part in error.absolute_path]
    return ".".join(parts) or "(gốc)"


def _describe(label: str, error: SchemaError) -> str:
    if error.validator == "required":
        match = re.search(r"'([^']+)'", error.message)
        missing = match.group(1) if match else "?"
        return f"{label} thiếu trường '{missing}'."
    reason = KEYWORD_VI.get(str(error.validator), "không hợp lệ")
    return f"{label} không đúng cấu trúc tại '{_path(error)}': {reason}."


def _check(label: str, validator: Draft202012Validator, data: object) -> None:
    errors = sorted(validator.iter_errors(data), key=lambda e: [str(p) for p in e.absolute_path])
    if errors:
        raise AppError(422, _describe(label, errors[0]))


def validate_plan(plan: object) -> None:
    _check("Mặt bằng", _PLAN_VALIDATOR, plan)


def validate_design(design: object) -> None:
    _check("Thiết kế", _DESIGN_VALIDATOR, design)


def validate_form_inputs(form_inputs: object) -> None:
    _check("Biểu mẫu", _FORM_VALIDATOR, {"form_inputs": form_inputs})
