FROM python:3.13-slim
RUN pip install --no-cache-dir docker
WORKDIR /proxy
COPY infra/build-proxy/policy.py infra/build-proxy/server.py ./
CMD ["python", "server.py"]
