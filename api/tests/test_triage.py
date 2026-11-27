"""Tests du routeur /triage — dépôts simulés, aucun appel modèle ni base."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

import analyse_tickets
from analyse_tickets import Rapport
from main import app
from routers import triage as routeur_triage

client = TestClient(app)

TICKETS = [
    {"id": f"TKT-{index:04d}", "event": f"alerte {index}", "host": f"SRV-{index:02d}"}
    for index in range(1, 6)
]


class FauxTickets:
    """Dépôt tickets en mémoire, à la place de PostgreSQL."""

    def __init__(self, jeux: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.jeux = (
            jeux
            if jeux is not None
            else {"tickets.json": TICKETS, "tickets-30.json": TICKETS[:2]}
        )
        self.appels: list[dict[str, Any]] = []

    def fichiers(self, **_: Any) -> list[dict[str, Any]]:
        return [
            {"nom": nom, "tickets": len(tickets)}
            for nom, tickets in sorted(self.jeux.items())
        ]

    def defaut(self, **_: Any) -> str:
        if "tickets.json" in self.jeux:
            return "tickets.json"
        return next(iter(sorted(self.jeux)), "")

    def lister(
        self,
        *,
        fichier: str | None = None,
        recherche: str | None = None,
        limite: int | None = None,
        **_: Any,
    ) -> list[dict[str, Any]]:
        self.appels.append({"fichier": fichier, "recherche": recherche, "limite": limite})
        tickets = list(self.jeux.get(fichier, []))
        return tickets[:limite] if limite is not None else tickets

    def compter(
        self, *, fichier: str | None = None, recherche: str | None = None, **_: Any
    ) -> int:
        return len(self.jeux.get(fichier, []))


class FauxTravaux:
    """Dépôt triage en mémoire : même contrat que `repository.triage`."""

    def __init__(self) -> None:
        self.travaux: dict[str, dict[str, Any]] = {}

    def creer(
        self,
        run_id: str,
        *,
        provider: str,
        fichier: str,
        total: int = 0,
        **_: Any,
    ) -> None:
        self.travaux[run_id] = {
            "job_id": run_id,
            "provider": provider,
            "fichier_tickets": fichier,
            "etat": "en_cours",
            "faits": 0,
            "total": total,
            "rapport": None,
            "erreur": None,
        }

    def progression(self, run_id: str, faits: int, total: int, **_: Any) -> None:
        travail = self.travaux.get(run_id)
        if travail is not None and travail["etat"] == "en_cours":
            travail["faits"] = faits
            travail["total"] = total

    def terminer(self, run_id: str, rapport: dict[str, Any], **_: Any) -> None:
        travail = self.travaux[run_id]
        travail["etat"] = "termine"
        travail["rapport"] = rapport
        travail["faits"] = rapport.get("analyses", travail["faits"])
        travail["total"] = rapport.get("total", travail["total"])

    def echouer(self, run_id: str, message: str, **_: Any) -> None:
        travail = self.travaux[run_id]
        travail["etat"] = "echec"
        travail["erreur"] = message

    def en_cours(self, provider: str, **_: Any) -> bool:
        return any(
            travail["etat"] == "en_cours" and travail["provider"] == provider
            for travail in self.travaux.values()
        )

    def lire(self, run_id: str, **_: Any) -> dict[str, Any] | None:
        return self.travaux.get(run_id)


@pytest.fixture(autouse=True)
def depots(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    faux_tickets = FauxTickets()
    faux_travaux = FauxTravaux()
    for nom in ("fichiers", "defaut", "lister", "compter"):
        monkeypatch.setattr(
            routeur_triage.depot_tickets, nom, getattr(faux_tickets, nom)
        )
    for nom in ("creer", "progression", "terminer", "echouer", "en_cours", "lire"):
        monkeypatch.setattr(
            routeur_triage.depot_triage, nom, getattr(faux_travaux, nom)
        )
    return SimpleNamespace(tickets=faux_tickets, travaux=faux_travaux)


def _rapport(provider: str = "ollama", total: int = 3) -> Rapport:
    return Rapport(
        provider=provider,
        model="phi4-mini" if provider == "ollama" else "gemini-3.5-flash-lite",
        total=total,
        par_severite={"HIGH": total, "MEDIUM": 0, "LOW": 0, "INCERTAIN": 0},
        echecs=0,
        duree_s=1.5,
        tokens_in=100 * total,
        tokens_out=30 * total,
        date="2026-10-22T12:00:00+02:00",
        details=[],
    )


def _demarrage_synchrone(
    monkeypatch: pytest.MonkeyPatch, appels: list[dict[str, Any]]
) -> None:
    """Remplace le fil d'exécution : le travail tourne dans la requête."""

    def faux_analyser(
        *, provider: str = "ollama", tickets: Any = None, progression: Any = None, **_: Any
    ) -> Rapport:
        lots = list(tickets or [])
        appels.append({"provider": provider, "tickets": lots})
        if progression:
            progression(0, len(lots))
            progression(len(lots), len(lots))
        return _rapport(provider, total=len(lots))

    monkeypatch.setattr(routeur_triage, "analyser_tickets", faux_analyser)
    monkeypatch.setattr(
        routeur_triage,
        "ecrire_rapport",
        lambda _: (analyse_tickets.RACINE / "api" / ".logs" / "triage-test.json"),
    )
    monkeypatch.setattr(
        routeur_triage,
        "_demarrer_en_fond",
        lambda job_id, provider, fichier, limite: routeur_triage._executer(
            job_id, provider, fichier, limite
        ),
    )


def test_triage_lance_le_script_et_renvoie_les_comptes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    appels: list[dict[str, Any]] = []
    _demarrage_synchrone(monkeypatch, appels)

    demarrage = client.post("/triage", json={"provider": "ollama"})

    assert demarrage.status_code == 202
    corps = demarrage.json()
    assert corps["provider"] == "ollama"
    assert corps["etat"] == "termine"
    assert corps["faits"] == len(TICKETS)
    assert corps["total"] == len(TICKETS)
    assert corps["fichier_tickets"] == "tickets.json"
    # Les boutons analysent les 50 premiers tickets du jeu par défaut.
    assert corps["rapport"]["par_severite"]["HIGH"] == len(TICKETS)
    assert corps["rapport"]["fichier"].endswith("triage-test.json")
    assert [appel["provider"] for appel in appels] == ["ollama"]
    assert [ticket["id"] for ticket in appels[0]["tickets"]] == [
        ticket["id"] for ticket in TICKETS
    ]

    # Le suivi par identifiant relit le même état.
    suivi = client.get(f"/triage/{corps['job_id']}")
    assert suivi.status_code == 200
    assert suivi.json()["etat"] == "termine"


def test_triage_choisit_le_fournisseur_demande(monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[dict[str, Any]] = []
    _demarrage_synchrone(monkeypatch, appels)

    corps = client.post("/triage", json={"provider": "gemini"}).json()

    assert [appel["provider"] for appel in appels] == ["gemini"]
    assert corps["rapport"]["provider"] == "gemini"
    assert corps["rapport"]["model"] == "gemini-3.5-flash-lite"


def test_triage_utilise_le_fournisseur_par_defaut(monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[dict[str, Any]] = []
    _demarrage_synchrone(monkeypatch, appels)

    corps = client.post("/triage", json={}).json()

    assert [appel["provider"] for appel in appels] == [routeur_triage.DEFAULT_PROVIDER]
    assert corps["provider"] == routeur_triage.DEFAULT_PROVIDER


def test_triage_refuse_un_fournisseur_inconnu() -> None:
    assert client.post("/triage", json={"provider": "mistral"}).status_code == 422


def test_triage_refuse_un_second_travail_du_meme_modele(
    depots: SimpleNamespace,
) -> None:
    depots.travaux.travaux["deja-la"] = {
        "job_id": "deja-la",
        "provider": "ollama",
        "fichier_tickets": "tickets.json",
        "etat": "en_cours",
        "faits": 0,
        "total": 0,
        "rapport": None,
        "erreur": None,
    }

    reponse = client.post("/triage", json={"provider": "ollama"})

    assert reponse.status_code == 409
    assert "ollama" in reponse.json()["detail"]


def test_triage_inconnu_renvoie_404() -> None:
    assert client.get("/triage/inconnu").status_code == 404


def test_triage_accepte_un_autre_jeu_de_tickets(
    monkeypatch: pytest.MonkeyPatch, depots: SimpleNamespace
) -> None:
    appels: list[dict[str, Any]] = []
    _demarrage_synchrone(monkeypatch, appels)

    corps = client.post(
        "/triage", json={"provider": "ollama", "fichier": "tickets-30.json"}
    ).json()

    assert corps["etat"] == "termine"
    assert corps["fichier_tickets"] == "tickets-30.json"
    assert depots.tickets.appels[0]["fichier"] == "tickets-30.json"
    assert len(appels[0]["tickets"]) == 2


def test_triage_respecte_la_limite_demandee(
    monkeypatch: pytest.MonkeyPatch, depots: SimpleNamespace
) -> None:
    appels: list[dict[str, Any]] = []
    _demarrage_synchrone(monkeypatch, appels)

    corps = client.post("/triage", json={"limite": 2}).json()

    assert depots.tickets.appels[0]["limite"] == 2
    assert len(appels[0]["tickets"]) == 2
    assert corps["etat"] == "termine"
    assert corps["total"] == 2


def test_triage_refuse_une_limite_hors_bornes() -> None:
    assert client.post("/triage", json={"limite": 0}).status_code == 422
    assert client.post("/triage", json={"limite": 501}).status_code == 422


def test_triage_refuse_un_fichier_inconnu() -> None:
    reponse = client.post("/triage", json={"fichier": "absent.json"})

    assert reponse.status_code == 404
    assert "absent.json" in reponse.json()["detail"]


def test_triage_refuse_un_chemin_hors_de_data() -> None:
    for chemin in ("../.env", "runbooks/../tickets.json", "/etc/passwd"):
        assert client.post("/triage", json={"fichier": chemin}).status_code == 422


def test_triage_sans_aucun_ticket_en_base(depots: SimpleNamespace) -> None:
    depots.tickets.jeux = {}

    reponse = client.post("/triage", json={"provider": "ollama"})

    assert reponse.status_code == 503
    assert "ingestion" in reponse.json()["detail"]


def test_liste_des_jeux_de_tickets() -> None:
    corps = client.get("/tickets/fichiers").json()
    par_nom = {entree["nom"]: entree["tickets"] for entree in corps["fichiers"]}

    assert corps["defaut"] == "tickets.json"
    assert par_nom == {"tickets-30.json": 2, "tickets.json": len(TICKETS)}


def test_liste_des_tickets_transmet_les_filtres(depots: SimpleNamespace) -> None:
    corps = client.get(
        "/tickets", params={"fichier": "tickets.json", "recherche": "SRV", "limite": 2}
    ).json()

    assert corps["total"] == len(TICKETS)
    assert len(corps["tickets"]) == 2
    assert depots.tickets.appels[-1] == {
        "fichier": "tickets.json",
        "recherche": "SRV",
        "limite": 2,
    }


def test_historique_transmet_les_filtres(monkeypatch: pytest.MonkeyPatch) -> None:
    recus: dict[str, Any] = {}

    def faux(**filtres: Any) -> dict[str, Any]:
        recus.update(filtres)
        return {"resultats": [], "total": 0, "limite": 10, "offset": 20}

    monkeypatch.setattr(routeur_triage.depot_triage, "historique", faux)

    reponse = client.get(
        "/triage/historique",
        params={
            "recherche": "SRV",
            "severite": "HIGH",
            "provider": "ollama",
            "fichier": "tickets.json",
            "statut": "ok",
            "limite": 10,
            "offset": 20,
        },
    )

    assert reponse.status_code == 200
    assert recus["recherche"] == "SRV"
    assert recus["severite"] == "HIGH"
    assert recus["provider"] == "ollama"
    assert recus["fichier"] == "tickets.json"
    assert recus["statut"] == "ok"
    assert recus["limite"] == 10
    assert recus["offset"] == 20


def test_historique_refuse_une_limite_trop_grande() -> None:
    assert client.get("/triage/historique", params={"limite": 500}).status_code == 422


def test_statistiques_renvoie_les_agregats(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        routeur_triage.depot_triage,
        "statistiques",
        lambda: {"total_tickets": 3, "par_severite": {"HIGH": 2}},
    )

    reponse = client.get("/triage/statistiques")

    assert reponse.status_code == 200
    assert reponse.json()["par_severite"]["HIGH"] == 2


def test_base_indisponible_donne_503(monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy.exc import OperationalError

    def panne() -> dict[str, Any]:
        raise OperationalError("SELECT 1", {}, Exception("connexion refusée"))

    monkeypatch.setattr(routeur_triage.depot_triage, "statistiques", panne)

    reponse = client.get("/triage/statistiques")

    assert reponse.status_code == 503
    assert "base de données" in reponse.json()["detail"]


def test_triage_signale_un_echec_sans_crasher(monkeypatch: pytest.MonkeyPatch) -> None:
    def analyse_cassee(**_: Any) -> Rapport:
        raise RuntimeError("API indisponible sur http://127.0.0.1:8000")

    monkeypatch.setattr(routeur_triage, "analyser_tickets", analyse_cassee)
    monkeypatch.setattr(
        routeur_triage,
        "_demarrer_en_fond",
        lambda job_id, provider, fichier, limite: routeur_triage._executer(
            job_id, provider, fichier, limite
        ),
    )

    corps = client.post("/triage", json={"provider": "ollama"}).json()

    assert corps["etat"] == "echec"
    assert "API indisponible" in corps["erreur"]
    assert corps["rapport"] is None
