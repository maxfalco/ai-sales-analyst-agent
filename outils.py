"""
outils.py
---------
Les "mains" de l'agent : les fonctions Python que Claude a le droit d'appeler.

Rappel du principe :
- Claude ne touche JAMAIS directement à la base de données.
- Il demande : "appelle l'outil executer_sql avec cette requête".
- C'est NOTRE code qui l'exécute, et qui peut donc refuser ce qui est dangereux.

Deux outils que Claude peut appeler :
  - executer_sql(...)    -> lance une requête SELECT et renvoie le résultat
  - creer_graphique(...) -> lance une requête et en fait un graphique

Et une fonction utilisée pour construire les instructions de l'agent :
  - decrire_schema()     -> la liste des tables et colonnes, avec leurs commentaires
"""

import os
import sqlite3
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
from dotenv import load_dotenv

# Charge le fichier .env dès maintenant : JEU_DE_DONNEES doit être connu
# avant de choisir la base (et pas seulement au lancement de l'application).
load_dotenv(Path(__file__).parent / ".env")

# Le jeu de données utilisé : "novapro" par défaut, ou "voitures" (préparé avec
# data/preparer_voitures.py). On le choisit dans le fichier .env (JEU_DE_DONNEES=voitures).
JEU_DE_DONNEES = os.getenv("JEU_DE_DONNEES", "novapro")
CHEMIN_BASE = Path(__file__).parent / "data" / f"{JEU_DE_DONNEES}.db"

# Garde-fous (modifiables)
NB_LIGNES_MAX_POUR_CLAUDE = 100   # au-delà, on tronque ce qu'on renvoie au modèle
DUREE_MAX_REQUETE_S = 10          # une requête plus longue est interrompue


class ErreurOutil(Exception):
    """Erreur renvoyée à Claude pour qu'il corrige sa requête."""


# ---------------------------------------------------------------------------
# Connexion en LECTURE SEULE
# ---------------------------------------------------------------------------

def _connexion_lecture_seule():
    """Ouvre la base en mode lecture seule ("mode=ro").

    Même si Claude écrivait une requête DELETE ou DROP par erreur,
    SQLite la refuserait. C'est le principe des permissions minimales.
    """
    if not CHEMIN_BASE.exists():
        if JEU_DE_DONNEES != "novapro":
            raise ErreurOutil(f"Base introuvable : {CHEMIN_BASE}. Lance d'abord "
                              f"le script de préparation (ex. data/preparer_{JEU_DE_DONNEES}.py).")
        # Premier lancement : on fabrique la base de données fictive
        from data import generer_donnees
        generer_donnees.main()
    con = sqlite3.connect(f"file:{CHEMIN_BASE}?mode=ro", uri=True)

    # Interrompt une requête trop longue (par exemple une jointure mal écrite)
    debut = time.time()
    con.set_progress_handler(
        lambda: 1 if time.time() - debut > DUREE_MAX_REQUETE_S else 0, 10_000
    )
    return con


def _verifier_requete(requete: str) -> str:
    """Deuxième garde-fou : on n'accepte qu'une seule requête de lecture."""
    requete = requete.strip().rstrip(";").strip()
    premier_mot = requete.split(maxsplit=1)[0].upper() if requete else ""
    if premier_mot not in ("SELECT", "WITH"):
        raise ErreurOutil("Seules les requêtes de lecture (SELECT ou WITH) sont autorisées.")
    if ";" in requete:
        raise ErreurOutil("Une seule requête à la fois, sans point-virgule au milieu.")
    return requete


# ---------------------------------------------------------------------------
# Description du schéma (injectée dans les instructions, pas un outil)
# ---------------------------------------------------------------------------

def decrire_schema() -> str:
    """Renvoie la structure de la base, commentaires compris.

    On renvoie le SQL de création des tables tel quel : il contient des
    commentaires (unités, formats de date, valeurs possibles) très utiles
    au modèle pour écrire des requêtes justes. C'est pour cela que chaque
    base (NovaPro, voitures) est créée avec un schéma commenté.
    """
    con = _connexion_lecture_seule()
    try:
        lignes = con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
        morceaux = []
        for nom, sql in lignes:
            nb = con.execute(f'SELECT COUNT(*) FROM "{nom}"').fetchone()[0]
            morceaux.append(f"-- Table {nom} ({nb} lignes)\n{sql.strip()}")
        return "\n\n".join(morceaux)
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Outil 1 : exécuter une requête SQL
# ---------------------------------------------------------------------------

def executer_sql(requete: str) -> pd.DataFrame:
    """Exécute une requête de lecture et renvoie un tableau pandas (DataFrame)."""
    requete = _verifier_requete(requete)
    con = _connexion_lecture_seule()
    try:
        return pd.read_sql_query(requete, con)
    except Exception as e:  # erreur de syntaxe, colonne inconnue, délai dépassé...
        raise ErreurOutil(f"La requête a échoué : {e}") from e
    finally:
        con.close()


def tableau_pour_claude(df: pd.DataFrame) -> str:
    """Transforme un DataFrame en texte lisible par le modèle.

    On limite le nombre de lignes : envoyer 10 000 lignes au modèle
    coûterait cher en tokens et ne l'aiderait pas à raisonner.
    """
    if df.empty:
        return "La requête n'a renvoyé aucune ligne."
    texte = df.head(NB_LIGNES_MAX_POUR_CLAUDE).to_csv(index=False)
    if len(df) > NB_LIGNES_MAX_POUR_CLAUDE:
        texte += (f"\n[... {len(df) - NB_LIGNES_MAX_POUR_CLAUDE} lignes supplémentaires "
                  "non affichées. Agrège davantage si tu as besoin de tout voir.]")
    return texte


# ---------------------------------------------------------------------------
# Outil 2 : créer un graphique
# ---------------------------------------------------------------------------

TYPES_GRAPHIQUES = ["barres", "lignes", "camembert", "nuage"]


def creer_graphique(requete: str, type_graphique: str, x: str, y: str,
                    titre: str, couleur: str | None = None):
    """Exécute une requête puis dessine le résultat avec Plotly.

    Renvoie (figure, DataFrame). La figure sera affichée par l'interface.
    """
    df = executer_sql(requete)
    if df.empty:
        raise ErreurOutil("La requête du graphique n'a renvoyé aucune ligne.")

    colonnes = list(df.columns)
    for nom_param, col in (("x", x), ("y", y), ("couleur", couleur)):
        if col is not None and col not in colonnes:
            raise ErreurOutil(
                f"La colonne '{col}' (paramètre {nom_param}) n'existe pas dans le "
                f"résultat. Colonnes disponibles : {colonnes}"
            )

    options = dict(title=titre, template="plotly_white")
    if type_graphique == "barres":
        fig = px.bar(df, x=x, y=y, color=couleur, barmode="group", **options)
    elif type_graphique == "lignes":
        fig = px.line(df, x=x, y=y, color=couleur, markers=True, **options)
    elif type_graphique == "camembert":
        fig = px.pie(df, names=x, values=y, **options)
    elif type_graphique == "nuage":
        fig = px.scatter(df, x=x, y=y, color=couleur, hover_data=colonnes, **options)
    else:
        raise ErreurOutil(f"Type inconnu. Types possibles : {TYPES_GRAPHIQUES}")

    fig.update_layout(separators=", ")  # virgule décimale, espace pour les milliers
    return fig, df
