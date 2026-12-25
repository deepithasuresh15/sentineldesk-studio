FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY sentineldesk/ sentineldesk/
RUN useradd --system --create-home --uid 10001 sentinel && mkdir -p /app/data && chown -R sentinel:sentinel /app/data
USER sentinel
EXPOSE 8100
CMD ["python", "-m", "uvicorn", "sentineldesk.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8100"]
