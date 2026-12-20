FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/app/data/amigo.db \
    CHROMA_PERSIST_DIR=/app/data/chroma

COPY pyproject.toml README.md ./
COPY apps ./apps
COPY packages ./packages

# Install runtime dependencies without bundling local dev databases or secrets.
RUN mkdir -p /app/data/knowledge_base /app/data/chroma && \
    pip install --no-cache-dir . && \
    useradd -m -u 10001 amypo && \
    chown -R amypo:amypo /app

COPY --chown=amypo:amypo data/knowledge_base ./data/knowledge_base

USER amypo

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health')" || exit 1

CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
