"""Ingestion idempotente de `data/` dans PostgreSQL.

    uv run python ingest.py            # tickets, CVE et runbooks
    uv run python ingest.py --dossier ../autre-data

Rejouer l'ingestion ne duplique rien : les lignes sont mises à jour par clé, et
celles qui ont disparu du fichier source sont supprimées. Aucun appel modèle
ici : les embeddings des runbooks viendront de `api/rag/embeddings.py`.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

import db
from models import Cve, RunbookChunk, Ticket
from rag.chunking import decouper, titre

# api/ingest.py -> parents[0]=api, [1]=racine du dépôt.
RACINE = Path(__file__).resolve().parent.parent
DOSSIER_DONNEES = RACINE / "data"
DOSSIER_RUNBOOKS = "runbooks"
FICHIER_CVE = "cve.json"

# Colonnes mises à jour quand la clé existe déjà (jamais les clés elles-mêmes).
_COLONNES_TICKET = (
    "source",
    "categorie",
    "hote",
    "evenement",
    "produit",
    "horodatage",
    "cve",
    "donnees",
)
_COLONNES_CVE = ("description", "severite", "score", "produit", "donnees")
_COLONNES_CHUNK = ("titre", "contenu")


# --- Mise en forme ------------------------------------------------------------

def _texte(valeur: Any) -> str | None:
    if valeur is None:
        return None
    texte = str(valeur).strip()
    return texte or None


def _horodatage(valeur: Any) -> datetime | None:
    """`timestamp` ISO des tickets ; une valeur illisible donne NULL, pas une erreur."""
    if not isinstance(valeur, str):
        return None
    try:
        return datetime.fromisoformat(valeur.replace("Z", "+00:00"))
    except ValueError:
        return None


def _nombre(valeur: Any) -> float | None:
    try:
        return float(valeur) if valeur is not None else None
    except (TypeError, ValueError):
        return None


def ticket_depuis_json(ticket: dict[str, Any], fichier: str) -> dict[str, Any]:
    """Colonnes indexées d'un ticket ; le JSON d'origine est conservé tel quel."""
    identifiant = _texte(ticket.get("id"))
    if not identifiant:
        raise ValueError(f"ticket sans identifiant dans {fichier}")

    cve = ticket.get("missing_cve") or []
    if not isinstance(cve, list):
        cve = [cve]

    return {
        "id": identifiant,
        "fichier": fichier,
        "source": _texte(ticket.get("source")),
        "categorie": _texte(ticket.get("category")),
        "hote": _texte(ticket.get("host")),
        "evenement": _texte(ticket.get("event")),
        "produit": _texte(ticket.get("product")),
        "horodatage": _horodatage(ticket.get("timestamp")),
        "cve": [str(entree) for entree in cve if entree],
        "donnees": ticket,
    }


def cve_depuis_json(cve: dict[str, Any], fichier: str = FICHIER_CVE) -> dict[str, Any]:
    """Colonnes indexées d'une CVE ; les noms de champs varient selon les sources."""
    identifiant = _texte(cve.get("id") or cve.get("cve") or cve.get("cve_id"))
    if not identifiant:
        raise ValueError(f"CVE sans identifiant dans {fichier}")

    return {
        "id": identifiant,
        "description": _texte(cve.get("description") or cve.get("summary")),
        "severite": _texte(cve.get("severity") or cve.get("baseSeverity")),
        "score": _nombre(cve.get("score", cve.get("cvss", cve.get("baseScore")))),
        "produit": _texte(cve.get("product")),
        "donnees": cve,
    }


def chunks_depuis_runbook(nom: str, texte: str) -> list[dict[str, Any]]:
    """Morceaux d'un runbook, numérotés dans l'ordre du document."""
    return [
        {
            "runbook": nom,
            "titre": titre(texte),
            "position": position,
            "contenu": morceau,
        }
        for position, morceau in enumerate(decouper(texte))
    ]


# --- Écriture -----------------------------------------------------------------

def _upsert(
    ouverte: Session,
    modele: Any,
    lots: list[dict[str, Any]],
    index: list[Any],
    colonnes: tuple[str, ...],
) -> int:
    if not lots:
        return 0
    requete = pg_insert(modele).values(lots)
    requete = requete.on_conflict_do_update(
        index_elements=index,
        set_={colonne: getattr(requete.excluded, colonne) for colonne in colonnes},
    )
    ouverte.execute(requete)
    return len(lots)


def ingerer_tickets(ouverte: Session, dossier: Path | None = None) -> dict[str, int]:
    """Charge chaque `data/*.json` qui est une liste de tickets, par nom de fichier."""
    dossier = Path(dossier or DOSSIER_DONNEES)
    charges: dict[str, int] = {}
    for chemin in sorted(dossier.glob("*.json")):
        if chemin.name == FICHIER_CVE:
            continue
        try:
            donnees = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"ignore {chemin.name} : {exc}", file=sys.stderr)
            continue
        if not isinstance(donnees, list):
            continue

        lots = [
            ticket_depuis_json(ticket, chemin.name)
            for ticket in donnees
            if isinstance(ticket, dict)
        ]
        if not lots:
            continue

        # Un ticket retiré du fichier doit disparaître de la base.
        ouverte.execute(
            delete(Ticket).where(
                Ticket.fichier == chemin.name,
                Ticket.id.not_in([lot["id"] for lot in lots]),
            )
        )
        charges[chemin.name] = _upsert(
            ouverte,
            Ticket,
            lots,
            [Ticket.fichier, Ticket.id],
            _COLONNES_TICKET,
        )
    return charges


def ingerer_cves(ouverte: Session, dossier: Path | None = None) -> int:
    """Charge `data/cve.json` s'il existe (liste d'objets avec identifiant)."""
    chemin = Path(dossier or DOSSIER_DONNEES) / FICHIER_CVE
    if not chemin.is_file():
        return 0
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    if not isinstance(donnees, list):
        raise ValueError(f"{FICHIER_CVE} doit contenir une liste de CVE")

    lots = [cve_depuis_json(cve) for cve in donnees if isinstance(cve, dict)]
    ouverte.execute(
        delete(Cve).where(Cve.id.not_in([lot["id"] for lot in lots])) if lots else delete(Cve)
    )
    return _upsert(ouverte, Cve, lots, [Cve.id], _COLONNES_CVE)


def ingerer_runbooks(ouverte: Session, dossier: Path | None = None) -> dict[str, int]:
    """Découpe chaque `data/runbooks/**/*.md` en morceaux indexables."""
    dossier = Path(dossier or DOSSIER_DONNEES / DOSSIER_RUNBOOKS)
    charges: dict[str, int] = {}
    if not dossier.is_dir():
        return charges

    for chemin in sorted(dossier.rglob("*.md")):
        nom = chemin.relative_to(dossier).as_posix()
        lots = chunks_depuis_runbook(nom, chemin.read_text(encoding="utf-8"))

        # Les positions au-delà du nouveau découpage n'existent plus ; celles qui
        # restent sont mises à jour sans perdre leur embedding éventuel.
        ouverte.execute(
            delete(RunbookChunk).where(
                RunbookChunk.runbook == nom,
                RunbookChunk.position >= len(lots),
            )
        )
        charges[nom] = _upsert(
            ouverte,
            RunbookChunk,
            lots,
            [RunbookChunk.runbook, RunbookChunk.position],
            _COLONNES_CHUNK,
        )
    return charges


def ingerer_tout(ouverte: Session, dossier: Path | None = None) -> dict[str, Any]:
    dossier = Path(dossier or DOSSIER_DONNEES)
    tickets = ingerer_tickets(ouverte, dossier)
    cves = ingerer_cves(ouverte, dossier)
    runbooks = ingerer_runbooks(ouverte, dossier)
    return {
        "tickets": tickets,
        "cves": cves,
        "runbooks": runbooks,
        "total_tickets": sum(tickets.values()),
        "total_morceaux": sum(runbooks.values()),
    }


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(
        description="Charge data/ (tickets, CVE, runbooks) dans PostgreSQL."
    )
    analyseur.add_argument(
        "--dossier",
        type=Path,
        default=DOSSIER_DONNEES,
        help=f"répertoire de données (défaut : {DOSSIER_DONNEES.name}/)",
    )
    arguments = analyseur.parse_args(argv)

    with db.session() as ouverte:
        resultat = ingerer_tout(ouverte, arguments.dossier)

    for nom, nombre in sorted(resultat["tickets"].items()):
        print(f"  {nom:<24} {nombre:>4} tickets")
    if resultat["cves"]:
        print(f"  {FICHIER_CVE:<24} {resultat['cves']:>4} CVE")
    for nom, nombre in sorted(resultat["runbooks"].items()):
        print(f"  {nom:<24} {nombre:>4} morceaux")
    print(
        f"\n{resultat['total_tickets']} tickets, {resultat['cves']} CVE, "
        f"{resultat['total_morceaux']} morceaux de runbook ingérés."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
