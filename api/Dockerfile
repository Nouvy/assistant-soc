# Image de l'API assistant-soc.
# Contexte de build = racine du dépôt (voir docker-compose.yml) : le code est
# dans api/, les données lues par le script dans data/.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# uv reste l'outil de dépendances du projet (aucun pip install applicatif).
RUN pip install --no-cache-dir "uv>=0.9,<1"

WORKDIR /app/api

# Dépendances d'abord : la couche est réutilisée tant que uv.lock ne change pas.
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Code de l'API, puis les données (l'app les lit dans ../data).
COPY api/ ./
COPY data/ /app/data

# L'application tourne sous un compte non privilégié.
RUN useradd --system --uid 10001 --create-home app \
    && chown -R app:app /app
USER app

EXPOSE 8000

CMD ["/app/api/.venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
