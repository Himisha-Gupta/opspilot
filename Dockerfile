FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m planner && mkdir /data && chown planner /data /app
COPY gemini.py app.py engine.py inventory.csv history.html index.html ./
USER planner
ENV DB_PATH=/data/ops.db OPENBLAS_NUM_THREADS=1
CMD ["sh","-c","exec python -m uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
