# EVA - imagem CPU-only para prototipo academico.
# Para GPU, troque a base por nvidia/cuda:* e instale torch+cu118.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    EVA_AZURE_MODE=mock \
    EVA_DATA_DIR=/app/data \
    EVA_REPORT_DIR=/app/data/reports \
    EVA_AUDIT_LOG=/app/data/audit.log

# Dependencias de sistema para opencv (libGL, libglib).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Por que copiar so requirements primeiro: maximiza cache layer.
COPY requirements-core.txt requirements-ml.txt requirements.txt ./
ARG INSTALL_ML=true
RUN if [ "$INSTALL_ML" = "true" ]; then \
        pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt ; \
    else \
        pip install -r requirements-core.txt ; \
    fi

COPY src/ src/
COPY scripts/ scripts/
COPY tests/ tests/
COPY pyproject.toml README.md ./

# Instala o pacote eva em modo editavel (usa src-layout do pyproject).
RUN pip install -e .

RUN mkdir -p /app/data/reports

EXPOSE 8000

# Healthcheck simples
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import httpx; httpx.get('http://localhost:8000/health', timeout=3).raise_for_status()"

CMD ["uvicorn", "eva.main:app", "--host", "0.0.0.0", "--port", "8000"]
