# =============================================================================
# VayuShield AI — Production Docker Image
# Multi-stage build for minimal attack surface and fast startup
# =============================================================================

# --------------- Stage 1: Builder ---------------
FROM python:3.14-slim AS builder

WORKDIR /build

# Install only production dependencies into a virtual environment
COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# --------------- Stage 2: Runtime ---------------
FROM python:3.14-slim AS runtime

# Security: run as non-root user
RUN groupadd --gid 1001 vayushield \
    && useradd --uid 1001 --gid 1001 --create-home --shell /bin/false vayushield

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Copy application source
COPY app/ ./app/
COPY static/ ./static/
COPY scripts/ ./scripts/
COPY .env.example ./.env.example
COPY pyproject.toml ./

# Create writable directories for SQLite database and logs
RUN mkdir -p /app/data /app/logs \
    && chown -R vayushield:vayushield /app

# Switch to non-root user
USER vayushield

# Default environment variables for cloud deployment
ENV ENVIRONMENT=production \
    HOST=0.0.0.0 \
    PORT=8000 \
    DATABASE_URL=sqlite:///./data/vayushield.db \
    LOG_LEVEL=INFO \
    CACHE_TTL_SECONDS=900

# Health check endpoint (checks actual livez probe using configured PORT)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, httpx; port = os.getenv('PORT', '8000'); r = httpx.get(f'http://127.0.0.1:{port}/livez'); exit(0 if r.status_code == 200 else 1)"

EXPOSE 8000

# Cloud Run and container platform compatible startup command using runtime $PORT
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --log-level info"]
