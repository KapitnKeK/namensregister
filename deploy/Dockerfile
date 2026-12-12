# Namensregister. Kontext: Repo-Wurzel   (docker build -f deploy/Dockerfile -t namensregister .)
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HOME=/tmp
RUN useradd -u 10001 -m -d /app app
WORKDIR /app
COPY server/requirements.txt .
RUN grep -v -i pytest requirements.txt > r.txt && pip install -r r.txt && rm r.txt
COPY server/dnsmaster ./dnsmaster
COPY web ./web
USER 10001
EXPOSE 8780
CMD ["uvicorn", "--app-dir", "/app", "dnsmaster.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8780"]
