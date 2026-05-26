FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    gcc g++ libcairo2 libcairo2-dev libpango-1.0-0 \
    libpango1.0-dev libpangocairo-1.0-0 libffi-dev \
    libssl-dev pkg-config && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1

# Ejecutar diagnóstico antes de iniciar
RUN echo "=== DIAGNÓSTICO EN BUILD ===" && python diagnostico.py

RUN printf '#!/bin/bash\n\
echo "=== DIAGNÓSTICO AL INICIAR LA APLICACION ==="\n\
python diagnostico.py\n\
echo "=== INICIANDO APP ==="\n\
exec gunicorn main:app --bind 0.0.0.0:$PORT --timeout 120 --workers 2 --threads 4\n' > /app/start.sh && chmod +x /app/start.sh

CMD ["bash", "./start.sh"]