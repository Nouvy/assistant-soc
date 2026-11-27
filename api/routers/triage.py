"""Routeur /triage — lance l'analyse du jeu de tickets et suit son avancement.

Le travail lui-même vit dans `analyse_tickets` (script CLI réutilisable) : ce
routeur ne fait que démarrer le script en tâche de fond et exposer sa
progression. Aucun appel modèle n'est écrit ici (cf. AGENTS.md).

Le suivi est persisté (`triage_runs`, `triage_results`) : `GET /triage/{id}` lit
la base, donc un redémarrage de l'API ne perd plus un travail terminé.
"""

from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from analyse_tickets import (
    FICHIER_DEFAUT,
    LIMITE_DEFAUT,
    RACINE,
    analyser_tickets,
    ecrire_rapport,
)
from llm.clients import DEFAULT_PROVIDER
from repository import tickets as depot_tickets
from repository import triage as depot_triage

logger = logging.getLogger(__name__)
router = APIRouter(tags=["triage"])

# Un seul travail en cours par fournisseur : on ne lance pas deux fois la même
# passe sur le même modèle (Ollama les sérialiserait de toute façon). Cet état
# est lu en base, pas en mémoire.
_MAX_TICKETS = 500


def _base_indisponible(exc: Exception) -> HTTPException:
    """Base arrêtée ou injoignable : 503 explicite, jamais une 500 opaque."""
    logger.warning("base de données indisponible : %s", exc)
    return HTTPException(
        status_code=503,
        detail="base de données injoignable : démarrer le service db (docker compose up -d db)",
    )


class TriageRequest(BaseModel):
    # Fournisseur inconnu : rejeté en 422 avant tout appel.
    provider: Literal["gemini", "ollama"] = DEFAULT_PROVIDER
    # Jeu de tickets ingéré (nom du fichier d'origine) ; absent = `tickets.json`.
    fichier: str | None = None
    # Nombre de tickets analysés par la passe.
    limite: int = Field(default=LIMITE_DEFAUT, ge=1, le=_MAX_TICKETS)


class TriageResponse(BaseModel):
    job_id: str
    provider: str
    fichier_tickets: str
    etat: Literal["en_cours", "termine", "echec"]
    faits: int
    total: int
    rapport: dict[str, Any] | None = None
    erreur: str | None = None


def _executer(job_id: str, provider: str, fichier: str, limite: int) -> None:
    """Corps de la tâche de fond : lecture des tickets en base, puis le script."""

    def progression(faits: int, total: int) -> None:
        try:
            depot_triage.progression(job_id, faits, total)
        except SQLAlchemyError as exc:
            # Le suivi ne doit jamais interrompre une analyse en cours.
            logger.warning("progression non enregistrée (%s) : %s", job_id, exc)

    try:
        tickets = depot_tickets.lister(fichier=fichier, limite=limite)
        rapport = analyser_tickets(
            provider=provider,
            tickets=tickets,
            progression=progression,
        )
    except Exception as exc:  # noqa: BLE001 — remonté tel quel à la page
        try:
            depot_triage.echouer(job_id, str(exc))
        except SQLAlchemyError as enregistrement:
            logger.error("échec non enregistré (%s) : %s", job_id, enregistrement)
        return

    contenu = rapport.vers_dict()
    # Le nom du jeu analysé est conservé avec chaque résultat (l'export JSON a
    # déjà la clé `fichier` pour le chemin du rapport, d'où `fichier_source`).
    contenu["fichier_source"] = fichier
    try:
        contenu["fichier"] = str(ecrire_rapport(rapport).relative_to(RACINE))
    except OSError:
        # Un disque en lecture seule ne doit pas invalider une analyse réussie.
        contenu["fichier"] = None

    try:
        depot_triage.terminer(
            job_id,
            contenu,
            tickets={str(ticket.get("id")): ticket for ticket in tickets},
        )
    except SQLAlchemyError as exc:
        logger.error("rapport non enregistré (%s) : %s", job_id, exc)


def _demarrer_en_fond(job_id: str, provider: str, fichier: str, limite: int) -> None:
    """Point de couture : les tests le remplacent par un appel synchrone."""
    threading.Thread(
        target=_executer,
        args=(job_id, provider, fichier, limite),
        name=f"triage-{job_id}",
        daemon=True,
    ).start()


@router.get("/tickets")
def lister_tickets(
    fichier: str | None = None,
    recherche: str | None = None,
    limite: int | None = Query(default=None, ge=1, le=_MAX_TICKETS),
) -> dict[str, Any]:
    """Tickets ingérés, filtrables par jeu, mot-clé et nombre."""
    try:
        return {
            "tickets": depot_tickets.lister(
                fichier=fichier, recherche=recherche, limite=limite
            ),
            "total": depot_tickets.compter(fichier=fichier, recherche=recherche),
        }
    except SQLAlchemyError as exc:
        raise _base_indisponible(exc) from exc


@router.get("/tickets/fichiers")
def fichiers_de_tickets() -> dict[str, Any]:
    """Les jeux de tickets ingérés, pour le sélecteur de la page."""
    try:
        return {
            "fichiers": depot_tickets.fichiers(),
            "defaut": depot_tickets.defaut(),
        }
    except SQLAlchemyError as exc:
        raise _base_indisponible(exc) from exc


@router.post("/triage", response_model=TriageResponse, status_code=202)
def lancer_triage(requete: TriageRequest) -> TriageResponse:
    # Le nom de fichier est validé avant tout démarrage : une valeur inconnue se
    # voit tout de suite (404) au lieu d'échouer dans la tâche de fond.
    if requete.fichier is not None and Path(requete.fichier).name != requete.fichier:
        raise HTTPException(
            status_code=422, detail="indiquer un nom de fichier de data/, sans chemin"
        )

    try:
        disponibles = {
            entree["nom"]: entree["tickets"] for entree in depot_tickets.fichiers()
        }
        defaut = depot_tickets.defaut()
    except SQLAlchemyError as exc:
        raise _base_indisponible(exc) from exc

    if not disponibles:
        raise HTTPException(
            status_code=503,
            detail="aucun ticket en base : lancer l'ingestion (python ingest.py)",
        )

    fichier = requete.fichier or defaut or FICHIER_DEFAUT
    if fichier not in disponibles:
        raise HTTPException(
            status_code=404, detail=f"fichier de tickets inconnu : {fichier}"
        )

    try:
        if depot_triage.en_cours(requete.provider):
            raise HTTPException(
                status_code=409,
                detail=f"une analyse {requete.provider} est déjà en cours",
            )
        job_id = uuid.uuid4().hex[:12]
        depot_triage.creer(
            job_id,
            provider=requete.provider,
            fichier=fichier,
            total=disponibles[fichier],
        )
        etat = depot_triage.lire(job_id)
    except SQLAlchemyError as exc:
        raise _base_indisponible(exc) from exc

    _demarrer_en_fond(job_id, requete.provider, fichier, requete.limite)
    if etat is None:
        raise HTTPException(status_code=500, detail=f"travail non enregistré : {job_id}")
    return TriageResponse(**etat)


@router.get("/triage/historique")
def historique(
    recherche: str | None = None,
    severite: str | None = None,
    provider: str | None = None,
    fichier: str | None = None,
    statut: Literal["ok", "erreur"] | None = None,
    depuis: datetime | None = None,
    limite: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Tickets analysés, filtrables et paginés."""
    try:
        return depot_triage.historique(
            recherche=recherche,
            severite=severite,
            provider=provider,
            fichier=fichier,
            statut=statut,
            depuis=depuis,
            limite=limite,
            offset=offset,
        )
    except SQLAlchemyError as exc:
        raise _base_indisponible(exc) from exc


@router.get("/triage/statistiques")
def statistiques() -> dict[str, Any]:
    """Agrégats du tableau de bord (sévérités, jours, hôtes, tokens...)."""
    try:
        return depot_triage.statistiques()
    except SQLAlchemyError as exc:
        raise _base_indisponible(exc) from exc


@router.get("/triage/{job_id}", response_model=TriageResponse)
def etat_triage(job_id: str) -> TriageResponse:
    try:
        etat = depot_triage.lire(job_id)
    except SQLAlchemyError as exc:
        raise _base_indisponible(exc) from exc
    if etat is None:
        raise HTTPException(status_code=404, detail=f"travail inconnu : {job_id}")
    return TriageResponse(**etat)
