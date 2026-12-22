FROM python:3.11.13-slim
COPY webhook_receiver.py /app/webhook_receiver.py
USER nobody
ENV PYTHONUNBUFFERED=1
CMD ["python", "-I", "/app/webhook_receiver.py"]
