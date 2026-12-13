FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    BOOKING_DB=/data/studio-desk.sqlite3 HF_HOME=/data/huggingface
WORKDIR /app
COPY requirements.txt requirements-voice.txt ./
ARG INSTALL_LOCAL_WHISPER=0
RUN set -eu; \
    if [ "$INSTALL_LOCAL_WHISPER" = "1" ]; then req=requirements-voice.txt; else req=requirements.txt; fi; \
    pip install --no-cache-dir -r "$req"; \
    groupadd --gid 10001 studio; \
    useradd --uid 10001 --gid studio --no-create-home studio; \
    mkdir -p /data && chown studio:studio /data
COPY booking_agent ./booking_agent
USER studio
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/healthz', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "booking_agent.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
