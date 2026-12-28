"""
app.py
------
Interface web de l'agent, construite avec Streamlit.

Lancement :  streamlit run app.py
Puis ouvrir l'adresse affichée (en général http://localhost:8501).
"""

import os

import anthropic
import streamlit as st
from dotenv import load_dotenv

import agent
import outils

load_dotenv()

st.set_page_config(page_title="Agent analyste commercial", page_icon="📊", layout="wide")

# Présentation et questions d'exemple, pour chaque jeu de données
JEUX = {
    "novapro": {
        "description": "les ventes de **NovaPro Solutions** (entreprise B2B fictive, données 2024-2025)",
        "exemples": [
            "Comment a évolué le chiffre d'affaires entre 2024 et 2025 ?",
            "Quelle région inquiète le plus la direction, et pourquoi ?",
            "Quel commercial a le meilleur taux de marge, et lequel le pire ?",
            "Quels grands comptes risquons-nous de perdre ?",
            "Montre-moi la saisonnalité des ventes par mois.",
            "Quels commerciaux ont atteint leurs objectifs en 2025 ?",
        ],
    },
    "voitures": {
        "description": ("**558 000 ventes de voitures d'occasion aux enchères** "
                        "(États-Unis et Canada, fin 2014 - mi-2015)"),
        "exemples": [
            "Quelles marques se vendent le plus au-dessus de leur cote ?",
            "Quels grands vendeurs bradent le plus leurs véhicules ?",
            "Comment le kilométrage influence-t-il le prix de vente ?",
            "Dans quels États les voitures se vendent-elles le plus cher ?",
            "Les SUV se vendent-ils mieux que les berlines ?",
            "La note d'état justifie-t-elle les écarts de prix ?",
        ],
    },
}
JEU = JEUX.get(outils.JEU_DE_DONNEES, {"description": "vos données", "exemples": []})
QUESTIONS_EXEMPLES = JEU["exemples"]


# ---------------------------------------------------------------------------
# Récupération de la clé API
# ---------------------------------------------------------------------------
def lire_cle_api() -> str | None:
    """Cherche la clé : secrets Streamlit (en ligne), puis fichier .env (en local)."""
    try:
        if "ANTHROPIC_API_KEY" in st.secrets:
            return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        pass  # pas de fichier de secrets : normal en local
    return os.getenv("ANTHROPIC_API_KEY")


# ---------------------------------------------------------------------------
# Mémoire de la session (conservée tant que la page reste ouverte)
# ---------------------------------------------------------------------------
if "affichage" not in st.session_state:
    st.session_state.affichage = []    # ce qu'on montre à l'écran
    st.session_state.historique = []   # ce qu'on renvoie à Claude
    st.session_state.tokens = [0, 0]   # entrée, sortie


# ---------------------------------------------------------------------------
# Barre latérale
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Réglages")
    cle = lire_cle_api()
    if not cle:
        cle = st.text_input("Clé API Anthropic", type="password",
                            help="Commence par sk-ant-. Elle n'est pas enregistrée.")
    modele = st.selectbox("Modèle", ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"],
                          help="Haiku : moins cher. Sonnet : meilleur équilibre. Opus : le plus puissant.")

    st.header("💡 Exemples")
    question_exemple = None
    for q in QUESTIONS_EXEMPLES:
        if st.button(q, width="stretch"):
            question_exemple = q

    st.divider()
    if st.button("🗑️ Nouvelle conversation", width="stretch"):
        st.session_state.affichage, st.session_state.historique = [], []
        st.rerun()
    entree, sortie = (f"{n:,}".replace(",", " ") for n in st.session_state.tokens)
    st.caption(f"Tokens utilisés : {entree} en entrée, {sortie} en sortie")


# ---------------------------------------------------------------------------
# Affichage d'une réponse et de son raisonnement
# ---------------------------------------------------------------------------
def afficher_etapes(etapes, numero_message):
    """Montre les graphiques, puis le détail des requêtes dans un volet repliable.

    numero_message sert à donner un identifiant unique à chaque graphique.
    """
    for i, etape in enumerate(etapes):
        if etape.graphique is not None:
            st.plotly_chart(etape.graphique, width="stretch",
                            key=f"graphique-{numero_message}-{i}")
    if etapes:
        with st.expander(f"🔍 Comment j'ai trouvé ({len(etapes)} requête(s))"):
            for i, etape in enumerate(etapes, 1):
                st.markdown(f"**{i}. {etape.objectif or etape.outil}**")
                st.code(etape.requete.strip(), language="sql")
                if etape.erreur:
                    st.error(etape.erreur)
                elif etape.tableau is not None:
                    st.dataframe(etape.tableau, width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# Page principale
# ---------------------------------------------------------------------------
st.title("📊 Agent analyste commercial")
st.markdown(
    f"Posez une question en français sur {JEU['description']}. L'agent écrit le SQL, "
    "l'exécute, trace un graphique si besoin et vous livre son analyse."
)

for numero, message in enumerate(st.session_state.affichage):
    with st.chat_message(message["role"]):
        st.markdown(message["texte"])
        afficher_etapes(message.get("etapes", []), numero)

question = st.chat_input("Posez votre question…") or question_exemple

if question:
    if not cle:
        st.warning("Ajoutez d'abord votre clé API dans la barre latérale.")
        st.stop()

    st.session_state.affichage.append({"role": "user", "texte": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.status("L'agent analyse les données…", expanded=True) as statut:
            def progression(etape):
                icone = "⚠️" if etape.erreur else "✅"
                st.write(f"{icone} {etape.objectif or etape.outil}")

            try:
                resultat = agent.poser_question(
                    question,
                    historique=st.session_state.historique,
                    client=anthropic.Anthropic(api_key=cle),
                    modele=modele,
                    a_chaque_etape=progression,
                )
            except anthropic.AuthenticationError:
                statut.update(label="Clé API refusée", state="error")
                st.error("La clé API est invalide. Vérifiez-la sur platform.claude.com.")
                st.stop()
            except anthropic.APIError as e:
                statut.update(label="Erreur de l'API", state="error")
                st.error(f"Erreur de l'API Anthropic : {e}")
                st.stop()
            statut.update(label="Analyse terminée", state="complete", expanded=False)

        st.markdown(resultat.reponse)
        afficher_etapes(resultat.etapes, len(st.session_state.affichage))

    st.session_state.historique = resultat.messages
    st.session_state.affichage.append(
        {"role": "assistant", "texte": resultat.reponse, "etapes": resultat.etapes}
    )
    st.session_state.tokens[0] += resultat.tokens_entree
    st.session_state.tokens[1] += resultat.tokens_sortie
    st.rerun()  # rafraîchit la page (et le compteur de tokens)
