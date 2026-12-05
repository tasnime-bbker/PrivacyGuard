FROM python:3.13-slim
WORKDIR /workspace/backend
RUN apt-get update && apt-get install -y --no-install-recommends nodejs tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/scripts ./scripts
COPY services/safe_inspect /workspace/services/safe_inspect
CMD ["uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log"]
