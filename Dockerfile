FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn==23.0.0
COPY app.py orders.json demo_hashes.json refund-policy.md ./
COPY refunds/*.py refunds/
COPY templates/index.html templates/
RUN chmod -R a+rX /srv && mkdir instance && chown 10001:10001 instance
USER 10001:10001
CMD ["sh","-c","exec gunicorn --workers 1 --bind 0.0.0.0:${PORT:-8080} 'app:create_app()'"]
