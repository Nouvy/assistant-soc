"""Configuration partagée des tests.

Les tests marqués `integration` touchent le réseau (appel Gemini réel) et ceux
marqués `db` exigent un PostgreSQL avec pgvector : les deux sont exclus par
défaut. Pour les lancer :

    uv run pytest -m integration -v
    TEST_DATABASE_URL=... uv run pytest -m db -v
"""

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: appel réel au fournisseur (réseau + clé), exclu par défaut",
    )
    config.addinivalue_line(
        "markers",
        "db: nécessite un PostgreSQL pgvector via TEST_DATABASE_URL, exclu par défaut",
    )
