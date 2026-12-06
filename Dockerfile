FROM python:3.13-alpine
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip setuptools wheel \
 && pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
 && python -m pip uninstall -y pip setuptools wheel \
 && python -c "import ensurepip,pathlib,shutil; shutil.rmtree(pathlib.Path(ensurepip.__file__).parent)" \
 && adduser -D -u 10001 app
COPY shop shop
COPY alembic alembic
COPY alembic.ini .
RUN mkdir /data && chown app:app /data
USER app
EXPOSE 8000
CMD ["uvicorn", "shop.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
