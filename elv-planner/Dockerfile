# Dockerfile nhiều tầng: (1) build giao diện bằng Node, (2) chạy backend Python bằng user không phải root.
# TRẠNG THÁI: khung, CHƯA build được trên máy phát triển (không có Docker). Xem ASSUMPTIONS.md.

# --- Tầng 1: build frontend -------------------------------------------------
FROM node:22-slim AS web-build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Tầng 2: chạy backend ----------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATA_DIR=/data

# Ghi chú về libredwg: chưa xác minh gói apt trong Debian (python:3.12-slim) có sẵn.
# Nếu cần đọc DWG, cài libredwg từ nguồn chính thức rồi thêm vào đây. Mặc định bỏ qua.
# (ezdxf đọc DXF thuần Python; pypdfium2 đi kèm binary PDFium.)

RUN groupadd --system --gid 10001 elv \
 && useradd --system --uid 10001 --gid elv --home /app --shell /usr/sbin/nologin elv \
 && mkdir -p /data/db /data/uploads /data/exports \
 && chown -R elv:elv /data

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install -r /app/backend/requirements.txt

COPY backend/app /app/backend/app
COPY backend/alembic /app/backend/alembic
COPY backend/alembic.ini /app/backend/alembic.ini
# Dữ liệu mẫu cho chế độ mô phỏng (.dockerignore chỉ cho qua *.plan.json).
COPY samples /app/samples
COPY --from=web-build /src/frontend/dist /app/frontend/dist

WORKDIR /app/backend
USER elv
EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"

# Một worker: tác vụ dọn file và khóa đăng nhập được thiết kế cho một tiến trình.
# --proxy-headers + FORWARDED_ALLOW_IPS: lấy IP thật từ Caddy để giới hạn tốc độ đúng.
# --no-access-log: không ghi log truy cập của uvicorn (ứng dụng tự ghi log JSON, không ghi nội dung).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--no-access-log"]
