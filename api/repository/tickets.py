"""Requêtes sur la table `tickets`.

Les routeurs et la CLI n'écrivent pas de SQL : ils passent par ces fonctions.
Chaque fonction accepte une session existante (`avec_session`) pour être
composable dans une transaction, sinon elle en ouvre une courte.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from analyse_tickets import FICHIER_DEFAUT
from db import session
from models import Ticket

_CHAMPS_RECHERCHE = (Ticket.hote, Ticket.evenement, Ticket.produit, Ticket.categorie)


def _conditions(fichier: str | None, recherche: str | None) -> list[Any]:
    conditions: list[Any] = []
    if fichier:
        conditions.append(Ticket.fichier == fichier)
    if recherche and recherche.strip():
        motif = f"%{recherche.strip()}%"
        conditions.append(or_(*(champ.ilike(motif) for champ in _CHAMPS_RECHERCHE)))
    return conditions


def _requete(fichier: str | None, recherche: str | None) -> Select[tuple[Ticket]]:
    return (
        select(Ticket)
        .where(*_conditions(fichier, recherche))
        .order_by(Ticket.fichier, Ticket.id)
    )


def lister(
    *,
    fichier: str | None = None,
    recherche: str | None = None,
    limite: int | None = None,
    avec_session: Session | None = None,
) -> list[dict[str, Any]]:
    """Tickets complets, dans l'ordre des identifiants ; `donnees` = JSON d'origine."""

    def _executer(ouverte: Session) -> list[dict[str, Any]]:
        requete = _requete(fichier, recherche)
        if limite is not None:
            requete = requete.limit(limite)
        return [ticket.donnees for ticket in ouverte.scalars(requete)]

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)


def compter(
    *,
    fichier: str | None = None,
    recherche: str | None = None,
    avec_session: Session | None = None,
) -> int:
    """Nombre de tickets correspondant aux mêmes filtres que `lister`."""

    def _executer(ouverte: Session) -> int:
        requete = select(func.count()).select_from(Ticket).where(
            *_conditions(fichier, recherche)
        )
        return int(ouverte.scalar(requete) or 0)

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)


def fichiers(avec_session: Session | None = None) -> list[dict[str, Any]]:
    """Jeux de tickets ingérés, au format attendu par l'interface : nom + nombre."""

    def _executer(ouverte: Session) -> list[dict[str, Any]]:
        lignes = ouverte.execute(
            select(Ticket.fichier, func.count())
            .group_by(Ticket.fichier)
            .order_by(Ticket.fichier)
        ).all()
        return [{"nom": nom, "tickets": int(total)} for nom, total in lignes]

    if avec_session is not None:
        return _executer(avec_session)
    with session() as ouverte:
        return _executer(ouverte)


def defaut(avec_session: Session | None = None) -> str:
    """Jeu choisi par défaut : `tickets.json` s'il existe, sinon le premier."""
    noms = [entree["nom"] for entree in fichiers(avec_session=avec_session)]
    if FICHIER_DEFAUT in noms:
        return FICHIER_DEFAUT
    return noms[0] if noms else ""
