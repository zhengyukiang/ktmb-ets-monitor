FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY i18n.py ktmb_client.py monitor.py state_sync.py ./
CMD ["python", "-u", "monitor.py"]
