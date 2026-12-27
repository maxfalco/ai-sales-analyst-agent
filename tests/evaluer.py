"""
evaluer.py
----------
Évaluation de l'agent AVEC la vraie API (coûte quelques centimes).

Principe : on pose des questions dont on connaît la bonne réponse
(les "histoires cachées" de generer_donnees.py) et on vérifie que
la réponse de l'agent contient les bons mots-clés.

À relancer après chaque modification des instructions (system prompt) :
c'est ce qui permet de savoir si un changement améliore ou dégrade l'agent.

Lancement :  python tests/evaluer.py
"""

import sys
import unicodedata
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))
import agent  # noqa: E402

load_dotenv(Path(__file__).parent.parent / ".env")

# (question, mots dont AU MOINS UN doit apparaître dans la réponse)
CAS_DE_TEST = [
    ("Quelle région a le plus reculé entre 2024 et 2025 ?",
     ["hauts-de-france"]),
    ("Quel commercial a le taux de marge le plus faible ?",
     ["julien morel"]),
    ("Quelle catégorie de produits a le plus progressé en 2025 ?",
     ["services"]),
    ("Quel est le mois le plus fort de l'année, en cumulant 2024 et 2025 ?",
     ["decembre"]),
    ("Quel est le mois le plus faible de l'année, en cumulant 2024 et 2025 ?",
     ["aout"]),
    ("Quel canal de vente progresse le plus en nombre de commandes ?",
     ["web"]),
]


def normaliser(texte: str) -> str:
    """Minuscules et sans accents, pour comparer sans se soucier de l'orthographe."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


def main():
    total = len(CAS_DE_TEST)
    print(f"Lancement de l'évaluation ({total} questions)…\n", flush=True)
    reussis, tokens = 0, 0
    for i, (question, attendus) in enumerate(CAS_DE_TEST, start=1):
        print(f"[{i}/{total}] En cours : {question}", flush=True)
        res = agent.poser_question(question)
        ok = any(normaliser(mot) in normaliser(res.reponse) for mot in attendus)
        reussis += ok
        tokens += res.tokens_entree + res.tokens_sortie
        print(f"  {'✓' if ok else '✗'} Terminé ({len(res.etapes)} requête(s))", flush=True)
        if not ok:
            print(f"   Attendu : {attendus}\n   Réponse : {res.reponse[:300]}…", flush=True)

    print(f"\nScore : {reussis}/{total}   —   {tokens:,} tokens utilisés"
          .replace(",", " "), flush=True)


if __name__ == "__main__":
    main()
