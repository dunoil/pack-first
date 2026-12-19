FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pack_first ./pack_first
COPY scripts ./scripts
EXPOSE 8000
CMD ["uvicorn", "pack_first.app:app", "--host", "0.0.0.0", "--port", "8000"]
