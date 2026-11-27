"""Tests de l'ingestion — conversions pures, aucune base ni réseau."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from ingest import chunks_depuis_runbook, cve_depuis_json, ticket_depuis_json

TICKET = {
    "id": "TKT-0001",
    "timestamp": "2026-10-31T22:05:22Z",
    "source": "Tenable Nessus",
    "category": "Mise à jour manquante",
    "host": "SRV-FILE01",
    "event": "KB manquante depuis 98 jours",
    "missing_cve": ["CVE-2026-0032", 42],
    "product": "Microsoft Exchange 2019",
}


def test_ticket_conserve_le_json_d_origine() -> None:
    colonnes = ticket_depuis_json(TICKET, "tickets.json")

    assert colonnes["donnees"] == TICKET
    assert colonnes["id"] == "TKT-0001"
    assert colonnes["fichier"] == "tickets.json"
    assert colonnes["source"] == "Tenable Nessus"
    assert colonnes["categorie"] == "Mise à jour manquante"
    assert colonnes["hote"] == "SRV-FILE01"
    assert colonnes["produit"] == "Microsoft Exchange 2019"
    assert colonnes["cve"] == ["CVE-2026-0032", "42"]
    assert colonnes["horodatage"] == datetime(
        2026, 10, 31, 22, 5, 22, tzinfo=timezone.utc
    )


def test_ticket_sans_identifiant_refuse() -> None:
    with pytest.raises(ValueError):
        ticket_depuis_json({"event": "sans id"}, "tickets.json")


def test_horodatage_illisible_donne_null() -> None:
    colonnes = ticket_depuis_json({"id": "TKT-1", "timestamp": "hier"}, "tickets.json")

    assert colonnes["horodatage"] is None
    assert colonnes["cve"] == []


def test_cve_accepte_plusieurs_noms_d_identifiant() -> None:
    for cle in ("id", "cve", "cve_id"):
        colonnes = cve_depuis_json({cle: "CVE-2026-1234", "description": "d", "score": "9.8"})

        assert colonnes["id"] == "CVE-2026-1234"
        assert colonnes["score"] == 9.8


def test_cve_au_score_illisible_donne_null() -> None:
    colonnes = cve_depuis_json({"id": "CVE-1", "cvss": "élevé"})

    assert colonnes["score"] is None


def test_cve_sans_identifiant_refusee() -> None:
    with pytest.raises(ValueError):
        cve_depuis_json({"description": "sans id"})


def test_runbook_decoupe_et_numerote() -> None:
    texte = "# Runbook phishing\n\n" + "\n\n".join(
        f"Étape {index} de la procédure." for index in range(10)
    )

    morceaux = chunks_depuis_runbook("phishing.md", texte)

    assert morceaux
    assert [morceau["position"] for morceau in morceaux] == list(range(len(morceaux)))
    assert all(morceau["runbook"] == "phishing.md" for morceau in morceaux)
    assert all(morceau["titre"] == "Runbook phishing" for morceau in morceaux)
