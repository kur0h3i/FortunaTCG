FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 FORTUNA_DB=/data/fortuna.db
WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt
COPY fortuna/ fortuna/
COPY generador/ generador/
COPY datos/ datos/
COPY static/ static/
COPY LICENSE ATRIBUCIONES.md ./
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin fortuna && mkdir /data && chown 10001 /data
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/salud', timeout=3).status == 200 else 1)"]
# Un solo worker: el candado de "un trabajo a la vez" y el hilo que vigila el generador viven en este proceso.
CMD ["uvicorn", "fortuna.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
