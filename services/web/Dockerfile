FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run inyecta $PORT. El chat espera al proveedor de IA, de ahí el timeout.
CMD ["sh", "-c", "gunicorn web.wsgi:application --workers 2 --threads 4 --timeout 100 --bind 0.0.0.0:${PORT:-8080}"]
