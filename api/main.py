import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from repository import triage as depot_triage
from routers.chat import router as chat_router
from routers.triage import router as triage_router

logger = logging.getLogger(__name__)

# Un seul `.env` pour tout le projet, à la racine du dépôt (cf. AGENTS.md).
# Chemin explicite : `uv run` s'exécute depuis `api/`, une recherche implicite
# ne trouverait rien.
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Au démarrage : aucun travail de triage ne survit à l'arrêt du processus.

    Les passes restées `en_cours` sont marquées interrompues, sinon
    `GET /triage/{id}` mentirait et un nouveau lancement serait refusé en 409.
    Une base arrêtée n'empêche pas l'API de démarrer (les routes répondront 503).
    """
    try:
        interrompus = depot_triage.interrompre("interrompu par un redémarrage de l'API")
        if interrompus:
            logger.info("%s travail(aux) de triage marqué(s) interrompu(s)", interrompus)
    except Exception as exc:  # noqa: BLE001 — la base peut être arrêtée au boot
        logger.warning("base indisponible au démarrage : %s", exc)
    yield


app = FastAPI(title="assistant-soc API", version="0.1.0", lifespan=lifespan)
app.include_router(chat_router)
app.include_router(triage_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Sonde de vie : ne dépend d'aucun service externe."""
    return {"status": "ok"}
