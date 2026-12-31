FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY checkout.py alembic.ini ./
COPY storage/ storage/
COPY migrations/ migrations/
COPY payment_service/ payment_service/
COPY order_service/ order_service/
USER 10001:10001
ENTRYPOINT ["python", "-m", "uvicorn", "--host", "0.0.0.0", "--port", "8000"]
CMD ["order_service.main:app"]
