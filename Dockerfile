FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CEDX_LLM_MODE=deterministic

WORKDIR /app

# Install deps first for layer caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# On container start: run the pipeline once (produces out/ bundle + banner),
# then serve the API so trace/replay endpoints are available.
CMD ["sh", "-c", "python -m app.cli demo && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
