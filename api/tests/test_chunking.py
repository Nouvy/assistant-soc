"""Tests du découpage des runbooks (api/rag/chunking.py)."""

from __future__ import annotations

import pytest

from rag.chunking import CHEVAUCHEMENT_DEFAUT, TAILLE_DEFAUT, decouper, titre


def test_texte_vide_ne_donne_aucun_morceau() -> None:
    assert decouper("") == []
    assert decouper("   \n\n  ") == []


def test_paragraphes_courts_regroupes_en_un_morceau() -> None:
    texte = "Premier paragraphe.\n\nDeuxième paragraphe.\n\nTroisième."

    morceaux = decouper(texte)

    assert morceaux == ["Premier paragraphe.\n\nDeuxième paragraphe.\n\nTroisième."]


def test_morceaux_respectent_la_taille_demandee() -> None:
    texte = "\n\n".join(f"Paragraphe numéro {index}." for index in range(20))

    morceaux = decouper(texte, taille=80, chevauchement=10)

    assert len(morceaux) > 1
    assert all(len(morceau) <= 80 for morceau in morceaux)


def test_paragraphe_trop_long_decoupe_avec_recouvrement() -> None:
    texte = "A" * 100

    morceaux = decouper(texte, taille=40, chevauchement=10)

    assert all(len(morceau) <= 40 for morceau in morceaux)
    assert morceaux[0] == "A" * 40
    # Les morceaux suivants recouvrent les 10 derniers caractères du précédent.
    assert morceaux[1].startswith(morceaux[0][-10:])
    # Le texte entier reste couvert, sans caractère inventé.
    assert "A" * 100 in "".join(morceaux)
    assert all(set(morceau) == {"A"} for morceau in morceaux)


def test_parametres_invalides_refuses() -> None:
    with pytest.raises(ValueError):
        decouper("texte", taille=0)
    with pytest.raises(ValueError):
        decouper("texte", taille=100, chevauchement=100)


def test_valeurs_par_defaut_bornees() -> None:
    assert TAILLE_DEFAUT > CHEVAUCHEMENT_DEFAUT > 0


def test_titre_lit_le_premier_titre_markdown() -> None:
    texte = "## Runbook — Phishing\n\nContenu."

    assert titre(texte) == "Runbook — Phishing"
    assert titre("Pas de titre ici.") is None
