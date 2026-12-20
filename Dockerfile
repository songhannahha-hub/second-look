FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 SECOND_LOOK_LIVE=0
COPY --chown=65532:65532 requirements-demo.txt .
RUN --mount=type=secret,id=ca,target=/tmp/ca.pem if [ -f /tmp/ca.pem ]; then export PIP_CERT=/tmp/ca.pem; fi; pip install --no-cache-dir -r requirements-demo.txt
COPY --chown=65532:65532 secondlook secondlook
COPY --chown=65532:65532 cases/demo.jsonl cases/dev.jsonl cases/
COPY --chown=65532:65532 mini/variants.parquet mini/components.parquet mini/stock.parquet mini/reservations.parquet mini/lines.parquet mini/
COPY --chown=65532:65532 conversation_baseline.sql .
COPY --chown=65532:65532 reports/results reports/results
USER 65532:65532
EXPOSE 8080
CMD ["python","-m","uvicorn","secondlook.hosted:factory","--factory","--host","0.0.0.0","--port","8080","--workers","1","--lifespan","off","--ws","none","--no-access-log"]
