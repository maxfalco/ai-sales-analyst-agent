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

import anthropic
from dotenv import load_dotenv

import outils

# Modèle utilisé. Sonnet est un bon équilibre qualité/prix pour écrire du SQL.
# Pour réduire les coûts pendant les tests, essaie "claude-haiku-5-5".
MODELE_PAR_DEFAUT = "claude-sonnet-5-6"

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
    return f"""Tu es un analyste commercial senior chez NovaPro Solutions, une entreprise \
française qui vend des logiciels, du matériel, des services et des formations à d'autres \
entreprises (B2B). Tu réponds aux questions de la direction commerciale en interrogeant \
la base de données de l'entreprise.

# Base de données (SQLite)
{outils.decrire_schema()}

Données disponibles : du 1er janvier 2024 au 31 décembre 2025.
Le chiffre d'affaires (CA) se calcule avec SUM(lignes_commande.montant_ht).
Le taux de marge se calcule avec SUM(marge) / SUM(montant_ht).
En SQLite, pour extraire l'année : substr(date_commande, 1, 4) ; le mois : substr(date_commande, 1, 7).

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
- Les montants sont en euros hors taxes (HT).
- Si la base ne permet pas de répondre, dis-le clairement.

# Format de la réponse finale (en français)
- **Verdict** : la réponse en une ou deux phrases, tranchée.
- **Chiffres clés** : 3 à 5 points, chiffres arrondis et formatés à la française
  (ex. 1,2 M€ ; 45 300 € ; 12,4 %).
- **Lecture business** : ce que ça signifie pour l'entreprise.
- **Recommandation** : une action concrète.
- **Limites** : ce que les données ne disent pas (une phrase).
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
            "de NovaPro et renvoie le résultat au format CSV (100 lignes maximum)."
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
