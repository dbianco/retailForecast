FROM python:3.11.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lag_exporter.py .
USER nobody
# src/ of the repository is mounted here, so the image holds no copy of F12's code.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src
CMD ["python", "lag_exporter.py"]
