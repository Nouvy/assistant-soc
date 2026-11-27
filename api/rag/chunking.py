"""Découpage des runbooks markdown en morceaux indexables.

Aucun appel modèle ici : la fonction est pure et testable, l'embedding des
morceaux viendra dans `api/rag/embeddings.py`.
"""

from __future__ import annotations

import re

TAILLE_DEFAUT = 1200
CHEVAUCHEMENT_DEFAUT = 200

_MOTIF_TITRE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", re.MULTILINE)
_MOTIF_PARAGRAPHE = re.compile(r"\n\s*\n")


def titre(texte: str) -> str | None:
    """Premier titre markdown du document, s'il y en a un."""
    trouve = _MOTIF_TITRE.search(texte)
    return trouve.group(1).strip() if trouve else None


def decouper(
    texte: str,
    taille: int = TAILLE_DEFAUT,
    chevauchement: int = CHEVAUCHEMENT_DEFAUT,
) -> list[str]:
    """Morceaux d'au plus `taille` caractères, coupés aux frontières de paragraphes.

    Un paragraphe plus long que `taille` est découpé brutalement, avec
    `chevauchement` caractères de recouvrement pour ne pas perdre une phrase
    coupée en deux. Le résultat ne contient jamais de morceau vide.
    """
    if taille <= 0:
        raise ValueError("taille doit être positive")
    if not 0 <= chevauchement < taille:
        raise ValueError("chevauchement doit être dans [0, taille[")

    texte = texte.strip()
    if not texte:
        return []

    morceaux: list[str] = []
    courant = ""
    for paragraphe in (bloc.strip() for bloc in _MOTIF_PARAGRAPHE.split(texte)):
        if not paragraphe:
            continue

        if len(paragraphe) > taille:
            if courant:
                morceaux.append(courant)
                courant = ""
            pas = taille - chevauchement
            for depart in range(0, len(paragraphe), pas):
                morceaux.append(paragraphe[depart : depart + taille])
                if depart + taille >= len(paragraphe):
                    break
            continue

        if not courant:
            courant = paragraphe
        elif len(courant) + len(paragraphe) + 2 <= taille:
            courant = f"{courant}\n\n{paragraphe}"
        else:
            morceaux.append(courant)
            courant = paragraphe

    if courant:
        morceaux.append(courant)

    return [morceau.strip() for morceau in morceaux if morceau.strip()]
