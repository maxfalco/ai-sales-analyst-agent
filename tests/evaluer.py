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

import os
import sys
import unicodedata
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))
import agent  # noqa: E402
import outils  # noqa: E402

load_dotenv(Path(__file__).parent.parent / ".env")

# Cas de test pour chaque jeu de données :
# (question, mots dont AU MOINS UN doit apparaître dans la réponse)
CAS_PAR_JEU = {
    "novapro": [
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
        ("Quel commercial a le meilleur taux d'atteinte de ses objectifs de chiffre "
         "d'affaires sur l'ensemble de 2025 ?",
         ["paul girard"]),
    ],
    "voitures": [
        ("Quelle marque se vend le plus au-dessus de sa cote, en pourcentage ?",
         ["hummer"]),
        ("Quel vendeur a le plus grand nombre de ventes en double, c'est-à-dire de "
         "véhicules (même VIN) qu'il a vendus plusieurs fois ?",
         ["hollenshead"]),
        ("Quel mois les véhicules se sont-ils vendus le plus en dessous de leur cote ?",
         ["decembre 2014", "2014-12"]),
    ],
}
CAS_DE_TEST = CAS_PAR_JEU.get(outils.JEU_DE_DONNEES, [])


def normaliser(texte: str) -> str:
    """Minuscules et sans accents, pour comparer sans se soucier de l'orthographe."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


# Tarifs en dollars par million de tokens : (entrée, sortie)
# À mettre à jour si Anthropic change ses prix.
TARIFS = {
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

# Rubrique ajoutée à l'exercice 3 : on vérifie qu'elle apparaît bien
RUBRIQUE_ATTENDUE = "pour aller plus loin"


def main():
    # Le modèle testé : celui du fichier .env, sinon celui par défaut de agent.py
    modele = os.getenv("MODELE_CLAUDE", agent.MODELE_PAR_DEFAUT)
    print(f"Évaluation du modèle : {modele} · données : {outils.JEU_DE_DONNEES}\n")
    if not CAS_DE_TEST:
        print("Aucun cas de test pour ce jeu de données : ajoute-en dans CAS_PAR_JEU.")
        return

    justes, formats_ok, entree, sortie = 0, 0, 0, 0

    for question, attendus in CAS_DE_TEST:
        res = agent.poser_question(question, modele=modele)
        reponse = normaliser(res.reponse)

        # Mesure 1 : justesse (le bon résultat est-il dans la réponse ?)
        ok = any(normaliser(mot) in reponse for mot in attendus)
        # Mesure 2 : conformité (la rubrique demandée est-elle présente ?)
        format_ok = RUBRIQUE_ATTENDUE in reponse

        justes += ok
        formats_ok += format_ok
        entree += res.tokens_entree
        sortie += res.tokens_sortie

        print(f"{'✓' if ok else '✗'} {question}")
        print(f"   {len(res.etapes)} requête(s) · format {'✓' if format_ok else '✗'} · "
              f"{res.tokens_entree} tokens en entrée, {res.tokens_sortie} en sortie")
        if not ok:
            print(f"   Attendu : {attendus}\n   Réponse : {res.reponse[:300]}…")

    # Calcul du coût
    nb = len(CAS_DE_TEST)
    print("\n" + "=" * 60)
    print(f"Justesse   : {justes}/{nb}")
    print(f"Conformité : {formats_ok}/{nb}")
    print(f"Tokens     : {entree} en entrée, {sortie} en sortie "
          f"({entree / (entree + sortie):.0%} en entrée)")

    if modele in TARIFS:
        prix_entree, prix_sortie = TARIFS[modele]
        cout = entree * prix_entree / 1_000_000 + sortie * prix_sortie / 1_000_000
        print(f"Coût total : {cout:.4f} $   ·   par question : {cout / nb:.4f} $")
        print(f"Projection pour 1 000 questions : {cout / nb * 1000:.2f} $")
    else:
        print(f"Coût : tarif inconnu pour {modele}, ajoute-le dans TARIFS.")


if __name__ == "__main__":
    main()
