FROM scratch AS public_wheels
COPY hw4/deployment/empty-wheels/.keep /.keep

FROM python:3.12.12-slim@sha256:f3fa41d74a768c2fce8016b98c191ae8c1bacd8f1152870a3f9f87d350920b7c AS python-base
WORKDIR /app
ENV PYTHONUTF8=1 PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

FROM python-base AS dependencies
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_HTTP_TIMEOUT=180 UV_HTTP_RETRIES=5
COPY scripts/hw4-install-deps.sh /usr/local/lib/hw4-install-deps.sh
RUN --mount=type=bind,from=public_wheels,target=/public-wheels,ro sh /usr/local/lib/hw4-install-deps.sh bootstrap
COPY hw2/pyproject.toml hw2/uv.lock hw2/
RUN --mount=type=bind,from=public_wheels,target=/public-wheels,ro sh /usr/local/lib/hw4-install-deps.sh hw2
COPY hw3/pyproject.toml hw3/uv.lock hw3/
RUN --mount=type=bind,from=public_wheels,target=/public-wheels,ro sh /usr/local/lib/hw4-install-deps.sh hw3
COPY hw4/pyproject.toml hw4/uv.lock hw4/
RUN --mount=type=bind,from=public_wheels,target=/public-wheels,ro sh /usr/local/lib/hw4-install-deps.sh hw4

FROM python-base AS api
COPY --from=dependencies /app/hw2/.venv hw2/.venv
COPY --from=dependencies /app/hw3/.venv hw3/.venv
COPY --from=dependencies /app/hw4/.venv hw4/.venv
# .dockerignore allows only the named runtime modules, contracts and public corpus.
COPY hw2/ hw2/
COPY hw3/ hw3/
COPY hw4/ hw4/
COPY prompts/ prompts/
COPY data/ data/
RUN groupadd --gid 10001 adventure && useradd --uid 10001 --gid 10001 --create-home adventure \
    && install -d -m 0700 -o adventure -g adventure /app/hw4/runtime /app/data/hw2/indexes \
    && ln -s /opt/hw4-public-assets/models /app/data/hw2/models \
    && ln -s /opt/hw4-public-assets/tokenizer/tokenizer.json /app/data/hw2/tokenizer/tokenizer.json \
    && ln -s /opt/hw4-public-assets/tokenizer/sentence_bert_config.json /app/data/hw2/tokenizer/sentence_bert_config.json
USER 10001:10001
ENV HOME=/home/adventure PATH="/app/hw4/.venv/bin:${PATH}"
EXPOSE 8000
CMD ["/app/hw4/.venv/bin/python", "-m", "hw4.deployment.start"]
