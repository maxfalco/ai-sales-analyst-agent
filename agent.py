"""
agent.py
--------
Le "cerveau" de l'agent : la boucle qui fait dialoguer Claude et nos outils.

Comment ça marche, en 5 étapes (c'est la boucle d'un agent) :
  1. On envoie à Claude : la question + les règles + la liste des outils.
  2. Claude répond soit par du texte (il a fini), soit par une demande
     d'outil ("exécute cette requête SQL").
  3. Si c'est une demande d'outil, NOTRE code l'exécute.
  4. On renvoie le résultat à Claude, qui le lit.
  5. On recommence, jusqu'à la réponse finale ou la limite d'étapes.

Utilisation en ligne de commande :
    python agent.py "Quelle région a le plus progressé en 2025 ?"
"""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import anthropic
from dotenv import load_dotenv

import outils

# Modèle utilisé. Choisi après évaluation (exercice 5) : Haiku obtient le même
# score que Sonnet sur nos cas de test, pour environ 26 fois moins cher.
MODELE_PAR_DEFAUT = "claude-haiku-5-5"

# Garde-fou : nombre maximum d'allers-retours avec les outils par question.
# Sans limite, un agent qui se trompe peut tourner en rond et coûter cher.
ETAPES_MAX = 8


# ---------------------------------------------------------------------------
# 1. Les instructions de l'agent (le "system prompt")
# ---------------------------------------------------------------------------
# C'est la partie la plus importante : elle définit le rôle, la méthode et
# les règles. Le moindre changement ici change le comportement de l'agent.
#
# On y colle directement le schéma de la base. Avantage : l'agent connaît les
# tables dès le départ, sans dépenser une étape (et des tokens) à les découvrir.

def construire_instructions() -> str:
    # Le contexte métier (qui est l'entreprise, comment calculer le CA...) est
    # rangé dans un fichier à part : contextes/<jeu de données>.md.
    # Changer de données = changer de fichier, sans toucher au code.
    chemin_contexte = Path(__file__).parent / "contextes" / f"{outils.JEU_DE_DONNEES}.md"
    contexte = chemin_contexte.read_text(encoding="utf-8")

    return f"""{contexte}

# Base de données (SQLite)
{outils.decrire_schema()}

# Méthode
1. Si la question est floue, choisis l'interprétation la plus utile et dis laquelle.
2. Interroge la base avec l'outil executer_sql. Préfère des requêtes agrégées (GROUP BY)
   plutôt que de rapatrier des milliers de lignes.
3. Vérifie la cohérence des résultats (ordres de grandeur, totaux). Si un résultat
   semble bizarre, fais une requête de contrôle.
4. Quand une tendance, une comparaison ou une répartition se comprend mieux en image,
   crée UN graphique avec l'outil creer_graphique (pas plus de deux par réponse).
5. Ne dépasse pas {ETAPES_MAX - 2} requêtes au total.

# Règles absolues
- N'invente jamais un chiffre : chaque nombre cité doit venir d'une requête.
- Si la base ne permet pas de répondre, dis-le clairement.

# Format de la réponse finale (en français)
- **Verdict** : la réponse en une ou deux phrases, tranchée.
- **Chiffres clés** : 3 à 5 points, chiffres arrondis et formatés à la française
  (ex. 1,2 M ; 45 300 ; 12,4 %), avec l'unité monétaire indiquée dans le contexte.
- **Lecture business** : ce que ça signifie pour l'entreprise.
- **Recommandation** : une action concrète.
- **Limites** : ce que les données ne disent pas (une phrase).
- **Pour aller plus loin** : une question de suivi que la direction devrait se poser.
"""


# ---------------------------------------------------------------------------
# 2. La description des outils pour Claude
# ---------------------------------------------------------------------------
# Claude ne voit pas notre code Python : il ne voit que ces descriptions.
# Plus elles sont claires, mieux il utilise les outils.

OUTILS = [
    {
        "name": "executer_sql",
        "description": (
            "Exécute une requête SQL de lecture (SELECT ou WITH) sur la base SQLite "
            "décrite dans les instructions et renvoie le résultat au format CSV "
            "(100 lignes maximum)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "requete": {"type": "string", "description": "La requête SQL SQLite."},
                "objectif": {
                    "type": "string",
                    "description": "En quelques mots, ce que cette requête cherche à savoir.",
                },
            },
            "required": ["requete", "objectif"],
        },
    },
    {
        "name": "creer_graphique",
        "description": (
            "Exécute une requête SQL puis affiche son résultat sous forme de graphique "
            "pour l'utilisateur. La requête doit renvoyer les colonnes utilisées pour "
            "x, y et éventuellement couleur."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "requete": {"type": "string", "description": "Requête SQL fournissant les données."},
                "type_graphique": {"type": "string", "enum": outils.TYPES_GRAPHIQUES},
                "x": {"type": "string", "description": "Colonne de l'axe horizontal (ou des parts pour un camembert)."},
                "y": {"type": "string", "description": "Colonne des valeurs."},
                "couleur": {"type": "string", "description": "Colonne optionnelle pour distinguer des séries."},
                "titre": {"type": "string", "description": "Titre court et explicite du graphique."},
            },
            "required": ["requete", "type_graphique", "x", "y", "titre"],
        },
    },
]


# ---------------------------------------------------------------------------
# 3. Exécution d'un outil demandé par Claude
# ---------------------------------------------------------------------------

@dataclass
class Etape:
    """Trace d'un appel d'outil, pour l'afficher et pour le journal."""
    outil: str
    objectif: str
    requete: str
    tableau: object = None     # DataFrame pandas
    graphique: object = None   # figure Plotly
    erreur: str | None = None


def executer_outil(nom: str, parametres: dict) -> tuple[str, Etape, bool]:
    """Exécute l'outil demandé. Renvoie (texte pour Claude, étape, est_une_erreur)."""
    etape = Etape(outil=nom,
                  objectif=parametres.get("objectif") or parametres.get("titre", ""),
                  requete=parametres.get("requete", ""))
    try:
        if nom == "executer_sql":
            df = outils.executer_sql(parametres["requete"])
            etape.tableau = df
            return outils.tableau_pour_claude(df), etape, False

        if nom == "creer_graphique":
            fig, df = outils.creer_graphique(
                requete=parametres["requete"],
                type_graphique=parametres["type_graphique"],
                x=parametres["x"],
                y=parametres["y"],
                titre=parametres["titre"],
                couleur=parametres.get("couleur"),
            )
            etape.graphique, etape.tableau = fig, df
            return (f"Graphique affiché à l'utilisateur ({len(df)} points). Données :\n"
                    + outils.tableau_pour_claude(df)), etape, False

        raise outils.ErreurOutil(f"Outil inconnu : {nom}")

    except outils.ErreurOutil as e:
        # On renvoie l'erreur à Claude : il pourra corriger sa requête tout seul.
        etape.erreur = str(e)
        return str(e), etape, True


# ---------------------------------------------------------------------------
# 4. La boucle de l'agent
# ---------------------------------------------------------------------------

@dataclass
class Resultat:
    reponse: str
    etapes: list = field(default_factory=list)
    tokens_entree: int = 0
    tokens_sortie: int = 0
    messages: list = field(default_factory=list)  # historique, pour les questions de suivi


def poser_question(question: str, historique: list | None = None,
                   client=None, modele: str | None = None,
                   a_chaque_etape=None) -> Resultat:
    """Pose une question à l'agent et renvoie sa réponse finale.

    historique     : messages des échanges précédents (pour "et en 2024 ?").
    a_chaque_etape : fonction optionnelle appelée après chaque outil
                     (l'interface s'en sert pour afficher la progression).
    """
    client = client or anthropic.Anthropic()  # lit la clé ANTHROPIC_API_KEY
    modele = modele or os.getenv("MODELE_CLAUDE", MODELE_PAR_DEFAUT)
    instructions = construire_instructions()

    messages = list(historique or []) + [{"role": "user", "content": question}]
    resultat = Resultat(reponse="")

    for numero in range(ETAPES_MAX + 1):
        derniere_chance = numero == ETAPES_MAX
        reponse = client.messages.create(
            model=modele,
            max_tokens=2500,
            system=instructions,
            tools=OUTILS,
            # Au dernier tour, on interdit les outils : l'agent doit conclure.
            tool_choice={"type": "none"} if derniere_chance else {"type": "auto"},
            messages=messages,
        )

        # Suivi de la consommation (c'est ce qui est facturé)
        resultat.tokens_entree += reponse.usage.input_tokens
        resultat.tokens_sortie += reponse.usage.output_tokens

        messages.append({"role": "assistant", "content": reponse.content})

        # Claude a fini : il n'a demandé aucun outil
        if reponse.stop_reason != "tool_use":
            resultat.reponse = "\n".join(
                bloc.text for bloc in reponse.content if bloc.type == "text"
            ).strip()
            if reponse.stop_reason == "max_tokens":
                resultat.reponse += "\n\n⚠️ Réponse tronquée : la limite de longueur a été atteinte."
            break

        # Claude a demandé un ou plusieurs outils : on les exécute tous
        resultats_outils = []
        for bloc in reponse.content:
            if bloc.type != "tool_use":
                continue
            texte, etape, erreur = executer_outil(bloc.name, bloc.input)
            resultat.etapes.append(etape)
            if a_chaque_etape:
                a_chaque_etape(etape)
            resultats_outils.append({
                "type": "tool_result",
                "tool_use_id": bloc.id,   # relie le résultat à la bonne demande
                "content": texte,
                "is_error": erreur,
            })

        if numero == ETAPES_MAX - 1:
            resultats_outils.append({
                "type": "text",
                "text": "Limite de requêtes atteinte : rédige maintenant ta réponse finale "
                        "avec les résultats déjà obtenus.",
            })
        messages.append({"role": "user", "content": resultats_outils})

    resultat.messages = messages
    return resultat


# ---------------------------------------------------------------------------
# 5. Utilisation en ligne de commande
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    load_dotenv()  # charge la clé API depuis le fichier .env
    question = " ".join(sys.argv[1:]) or "Quelle région a le plus progressé entre 2024 et 2025 ?"
    print(f"Question : {question}\n")

    def afficher(etape: Etape):
        print(f"→ {etape.outil} : {etape.objectif}")
        print(f"  {etape.requete.strip()[:300]}")
        if etape.erreur:
            print(f"  ✗ {etape.erreur}")
        print()

    res = poser_question(question, a_chaque_etape=afficher)
    print("=" * 70)
    print(res.reponse)
    print("=" * 70)
    print(f"Tokens : {res.tokens_entree} en entrée, {res.tokens_sortie} en sortie")
