"""Persistance et lecture des passes de triage.

Le suivi ne dépend pas de la mémoire du processus : un travail terminé reste
consultable après un redémarrage, et un travail resté `en_cours` est marqué
interrompu au démarrage suivant (`interrompre`). L'historique et les statistiques
sont calculés en SQL, jamais en Python sur l'ensemble des lignes.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from db import session
from models import TriageResult, TriageRun

SEVERITES = ("HIGH", "MEDIUM", "LOW", "INCERTAIN")


def creer(
    run_id: str,
    *,
    provider: str,
    fichier: str,
    total: int = 0,
    avec_session: Session | None = None,
) -> None:
    def _executer(ouverte: Session) -> None:
        ouverte.add(
            TriageRun(
                id=run_id,
                provider=provider,
                fichier=fichier,
                etat="en_cours",
                faits=0,
                total=total,
            )
        )

    if avec_session is not None:
        _executer(avec_session)
    else:
        with session() as ouverte:
            _executer(ouverte)


def progression(
    run_id: str, faits: int, total: int, *, avec_session: Session | None = None
) -> None:
    def _executer(ouverte: Session) -> None:
        ouverte.execute(
            update(TriageRun)
            .where(TriageRun.id == run_id, TriageRun.etat == "en_cours")
            .values(faits=faits, total=total)
        )

    if avec_session is not None:
        _executer(avec_session)
    else:
        with session() as ouverte:
            _executer(ouverte)


def terminer(
    run_id: str,
    rapport: dict[str, Any],
    *,
    tickets: dict[str, dict[str, Any]] | None = None,
    avec_session: Session | None = None,
) -> None:
    """Clôt une passe : rapport complet + une ligne détaillée par ticket.

    `tickets` associe un identifiant au ticket analysé, recopié tel quel dans
    `triage_results.ticket` pour que l'historique reste lisible indépendamment
    des fichiers de `data/`.
    """
    tickets = tickets or {}

    def _executer(ouverte: Session) -> None:
        run = ouverte.get(TriageRun, run_id)
        if run is None:
            return
        run.etat = "termine"
        run.rapport = rapport
        run.erreur = None
        run.faits = int(rapport.get("analyses", run.total) or 0)
        run.total = int(rapport.get("total", run.total) or 0)

        ouverte.execute(delete(TriageResult).where(TriageResult.run_id == run_id))
        ouverte.add_all(
            [
                _ligne_resultat(run_id, detail, rapport, tickets)
                for detail in rapport.get("details") or []
                if detail.get("id")
            ]
        )

    if avec_session is not None:
        _executer(avec_session)
    else:
        with session() as ouverte:
            _executer(ouverte)


def _ligne_resultat(
    run_id: str,
    detail: dict[str, Any],
    rapport: dict[str, Any],
    tickets: dict[str, dict[str, Any]],
) -> TriageResult:
    identifiant = str(detail.get("id", ""))
    ticket = tickets.get(identifiant)
    return TriageResult(
        run_id=run_id,
        ticket_id=identifiant,
        severite=str(detail.get("severite", ""))[:16],
        modele=str(detail.get("modele") or rapport.get("model") or "")[:64] or None,
        tokens_in=int(detail.get("tokens_in") or 0),
        tokens_out=int(detail.get("tokens_out") or 0),
        erreur=detail.get("erreur"),
        fichier=str(rapport.get("fichier_source") or "")[:128] or None,
        hote=str((ticket or {}).get("host") or "")[:128] or None,
        categorie=str((ticket or {}).get("category") or "")[:128] or None,
        evenement=str((ticket or {}).get("event") or "") or None,
        explication=detail.get("explication"),
        actions=list(detail.get("actions") or []),
        ameliorations=list(detail.get("ameliorations") or []),
        confiance=detail.get("confiance"),
        duree_ms=int(detail.get("duree_ms") or 0),
        reponse=detail.get("reponse"),
        ticket=ticket,
    )


def echouer(
    run_id: str, message: str, *, avec_session: Session | None = None
) -> None:
    def _executer(ouverte: Session) -> None:
        ouverte.execute(
            update(TriageRun)
            .where(TriageRun.id == run_id)
            .values(etat="echec", erreur=message, maj_le=datetime.now(timezone.utc))
        )

    if avec_session is not None:
        _executer(avec_session)
    else:
        with session() as ouverte:
            _executer(ouverte)


def en_cours(provider: str, *, avec_session: Session | None = None) -> bool:
    """Un travail est déjà en cours pour ce fournisseur."""

    def _executer(ouverte: Session) -> bool:
        return (
            ouverte.scalar(
                select(TriageRun.id)
                .where(TriageRun.provider == provider, TriageRun.etat == "en_cours")
                .limit(1)
            )
            is not None
        )

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)


def lire(run_id: str, *, avec_session: Session | None = None) -> dict[str, Any] | None:
    """État d'un travail, sous la forme attendue par `TriageResponse`."""

    def _executer(ouverte: Session) -> dict[str, Any] | None:
        run = ouverte.get(TriageRun, run_id)
        if run is None:
            return None
        return {
            "job_id": run.id,
            "provider": run.provider,
            "fichier_tickets": run.fichier,
            "etat": run.etat,
            "faits": run.faits,
            "total": run.total,
            "rapport": run.rapport,
            "erreur": run.erreur,
        }

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)


def interrompre(raison: str, *, avec_session: Session | None = None) -> int:
    """Marque `echec` les travaux restés en cours (appelé au démarrage de l'API)."""

    def _executer(ouverte: Session) -> int:
        resultat = ouverte.execute(
            update(TriageRun)
            .where(TriageRun.etat == "en_cours")
            .values(etat="echec", erreur=raison, maj_le=datetime.now(timezone.utc))
        )
        return int(resultat.rowcount or 0)

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)


# --- Historique et statistiques ----------------------------------------------

def _resultat_vers_dict(resultat: TriageResult, run: TriageRun | None) -> dict[str, Any]:
    return {
        "id": resultat.id,
        "ticket_id": resultat.ticket_id,
        "severite": resultat.severite,
        "explication": resultat.explication,
        "actions": resultat.actions or [],
        "ameliorations": resultat.ameliorations or [],
        "confiance": resultat.confiance,
        "modele": resultat.modele,
        "tokens_in": resultat.tokens_in,
        "tokens_out": resultat.tokens_out,
        "duree_ms": resultat.duree_ms,
        "erreur": resultat.erreur,
        "fichier": resultat.fichier,
        "hote": resultat.hote,
        "categorie": resultat.categorie,
        "evenement": resultat.evenement,
        "reponse": resultat.reponse,
        "ticket": resultat.ticket,
        "run_id": resultat.run_id,
        "provider": run.provider if run is not None else None,
        "date": run.cree_le.isoformat() if run is not None and run.cree_le else None,
    }


def historique(
    *,
    recherche: str | None = None,
    severite: str | None = None,
    provider: str | None = None,
    fichier: str | None = None,
    statut: str | None = None,
    depuis: datetime | None = None,
    limite: int = 50,
    offset: int = 0,
    avec_session: Session | None = None,
) -> dict[str, Any]:
    """Tickets analysés, du plus récent au plus ancien, avec filtres et total."""

    def _executer(ouverte: Session) -> dict[str, Any]:
        conditions = []
        if recherche and recherche.strip():
            motif = f"%{recherche.strip()}%"
            conditions.append(
                or_(
                    TriageResult.ticket_id.ilike(motif),
                    TriageResult.hote.ilike(motif),
                    TriageResult.evenement.ilike(motif),
                    TriageResult.categorie.ilike(motif),
                    TriageResult.explication.ilike(motif),
                )
            )
        if severite:
            conditions.append(TriageResult.severite == severite)
        if provider:
            conditions.append(TriageRun.provider == provider)
        if fichier:
            conditions.append(TriageResult.fichier == fichier)
        if statut == "erreur":
            conditions.append(TriageResult.erreur.is_not(None))
        elif statut == "ok":
            conditions.append(TriageResult.erreur.is_(None))
        if depuis is not None:
            conditions.append(TriageRun.cree_le >= depuis)

        requete = (
            select(TriageResult, TriageRun)
            .join(TriageRun, TriageRun.id == TriageResult.run_id)
            .where(*conditions)
        )
        total = int(
            ouverte.scalar(select(func.count()).select_from(requete.subquery())) or 0
        )

        lignes = ouverte.execute(
            requete.order_by(TriageRun.cree_le.desc(), TriageResult.id)
            .limit(limite)
            .offset(offset)
        ).all()

        return {
            "resultats": [
                _resultat_vers_dict(resultat, run) for resultat, run in lignes
            ],
            "total": total,
            "limite": limite,
            "offset": offset,
        }

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)


def statistiques(*, avec_session: Session | None = None) -> dict[str, Any]:
    """Agrégats pour le tableau de bord (comptes, séries par jour, top hôtes...)."""

    def _executer(ouverte: Session) -> dict[str, Any]:
        jointure = TriageResult.__table__.join(
            TriageRun.__table__, TriageRun.id == TriageResult.run_id
        )

        total = int(ouverte.scalar(select(func.count()).select_from(TriageResult)) or 0)
        echecs = int(
            ouverte.scalar(
                select(func.count())
                .select_from(TriageResult)
                .where(TriageResult.erreur.is_not(None))
            )
            or 0
        )
        runs = int(ouverte.scalar(select(func.count()).select_from(TriageRun)) or 0)

        par_severite = {niveau: 0 for niveau in SEVERITES}
        for severite, nombre in ouverte.execute(
            select(TriageResult.severite, func.count()).group_by(TriageResult.severite)
        ):
            par_severite[str(severite)] = int(nombre)

        par_provider = {
            str(nom): int(nombre)
            for nom, nombre in ouverte.execute(
                select(TriageRun.provider, func.count(TriageResult.id))
                .select_from(jointure)
                .group_by(TriageRun.provider)
            )
        }

        par_fichier = [
            {"fichier": nom, "tickets": int(nombre)}
            for nom, nombre in ouverte.execute(
                select(TriageResult.fichier, func.count())
                .where(TriageResult.fichier.is_not(None))
                .group_by(TriageResult.fichier)
                .order_by(func.count().desc())
            )
        ]

        jours: dict[str, dict[str, Any]] = {}
        for jour, severite, nombre in ouverte.execute(
            select(func.date(TriageRun.cree_le), TriageResult.severite, func.count())
            .select_from(jointure)
            .group_by(func.date(TriageRun.cree_le), TriageResult.severite)
            .order_by(func.date(TriageRun.cree_le))
        ):
            cle = jour.isoformat() if hasattr(jour, "isoformat") else str(jour)
            ligne = jours.setdefault(
                cle,
                {
                    "date": cle,
                    "tickets": 0,
                    "HIGH": 0,
                    "MEDIUM": 0,
                    "LOW": 0,
                    "INCERTAIN": 0,
                },
            )
            ligne[str(severite)] = int(nombre)
            ligne["tickets"] += int(nombre)

        top_hotes = [
            {"hote": nom, "tickets": int(nombre)}
            for nom, nombre in ouverte.execute(
                select(TriageResult.hote, func.count())
                .where(TriageResult.hote.is_not(None))
                .group_by(TriageResult.hote)
                .order_by(func.count().desc())
                .limit(8)
            )
        ]

        top_categories = [
            {"categorie": nom, "tickets": int(nombre)}
            for nom, nombre in ouverte.execute(
                select(TriageResult.categorie, func.count())
                .where(TriageResult.categorie.is_not(None))
                .group_by(TriageResult.categorie)
                .order_by(func.count().desc())
                .limit(8)
            )
        ]

        tokens_in = int(
            ouverte.scalar(select(func.coalesce(func.sum(TriageResult.tokens_in), 0))) or 0
        )
        tokens_out = int(
            ouverte.scalar(select(func.coalesce(func.sum(TriageResult.tokens_out), 0))) or 0
        )
        confiance = ouverte.scalar(select(func.avg(TriageResult.confiance)))
        duree = ouverte.scalar(select(func.avg(TriageResult.duree_ms)))

        return {
            "total_tickets": total,
            "echecs": echecs,
            "analyses": runs,
            "par_severite": par_severite,
            "par_provider": par_provider,
            "par_fichier": par_fichier,
            "par_jour": [jours[cle] for cle in sorted(jours)],
            "top_hotes": top_hotes,
            "top_categories": top_categories,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "confiance_moyenne": (
                round(float(confiance), 3) if confiance is not None else None
            ),
            "duree_moyenne_ms": int(duree) if duree is not None else None,
        }

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)
