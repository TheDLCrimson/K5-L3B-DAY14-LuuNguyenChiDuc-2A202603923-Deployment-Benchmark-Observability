# Multi-stage build (criterion 1): install in one stage, ship only the result.

# ── Builder: resolves and installs the dependencies ──
FROM python:3.11-slim AS builder
WORKDIR /build
# Requirements first, so this slow layer stays cached while only the code changes.
COPY requirements.txt .
# Every dependency ships a ready-made wheel, so no compiler is needed.
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Runtime: a clean slim image without the build leftovers ──
FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

# Run as a user without root rights.
RUN useradd --system --uid 10001 --no-create-home appuser

WORKDIR /app
COPY --from=builder /install /usr/local
COPY app ./app
COPY utils ./utils

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('PORT', '8000'), timeout=3)"

# "sh -c" expands PORT, and "exec" makes uvicorn process 1 so it receives SIGTERM.
# The config is checked first: with several workers, uvicorn would keep restarting
# workers that fail on a bad config instead of exiting.
# The 25 s drain is shorter than the platform's 30 s before SIGKILL.
CMD ["sh", "-c", "python -c 'import app.config' && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --no-access-log --timeout-graceful-shutdown 25"]
