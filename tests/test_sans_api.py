"""
test_sans_api.py
----------------
Vérifie que les outils et la boucle de l'agent fonctionnent SANS clé API
(donc gratuitement). On remplace Claude par un "faux client" qui joue
un scénario écrit à l'avance.

Lancement :  python tests/test_sans_api.py
"""

import os
import sys
from pathlib import Path
from types import SimpleNamespace as Objet

sys.path.insert(0, str(Path(__file__).parent.parent))
# Ces tests vérifient la base NovaPro, quel que soit le réglage du fichier .env
os.environ["JEU_DE_DONNEES"] = "novapro"

import agent   # noqa: E402
import outils  # noqa: E402


def test_outils():
    # Le schéma liste bien nos tables
    schema = outils.decrire_schema()
    for table in ("commandes", "lignes_commande", "clients", "commerciaux", "objectifs"):
        assert table in schema, table

    # Une requête de lecture fonctionne
    df = outils.executer_sql("SELECT COUNT(*) AS n FROM commandes")
    assert df["n"][0] > 1000

    # Les requêtes d'écriture sont refusées (garde-fou n°1 : vérification du texte)
    for requete in ("DELETE FROM commandes", "DROP TABLE clients",
                    "SELECT 1; DELETE FROM commandes"):
        try:
            outils.executer_sql(requete)
            raise AssertionError(f"Aurait dû être refusée : {requete}")
        except outils.ErreurOutil:
            pass

    # Garde-fou n°2 : même une écriture déguisée en WITH échoue (base en lecture seule)
    try:
        outils.executer_sql("WITH x AS (SELECT 1) INSERT INTO produits VALUES (99,'a','b',1,1)")
        raise AssertionError("L'écriture aurait dû échouer")
    except outils.ErreurOutil:
        pass

    # Un graphique se construit, et une colonne inexistante est signalée clairement
    fig, df = outils.creer_graphique(
        "SELECT substr(date_commande,1,4) AS annee, SUM(montant_ht) AS ca "
        "FROM commandes JOIN lignes_commande USING (commande_id) GROUP BY annee",
        "barres", "annee", "ca", "CA par année")
    assert len(df) == 2
    try:
        outils.creer_graphique("SELECT 1 AS a, 2 AS b", "barres", "a", "inexistante", "t")
        raise AssertionError("Colonne inexistante non détectée")
    except outils.ErreurOutil as e:
        assert "inexistante" in str(e)
    print("✓ Outils OK")


class FauxClient:
    """Imite client.messages.create() en rejouant des réponses prévues."""

    def __init__(self, reponses):
        self.reponses = list(reponses)
        self.appels = []
        self.messages = self

    def create(self, **kwargs):
        self.appels.append(kwargs)
        return self.reponses.pop(0)


def bloc_outil(identifiant, nom, parametres):
    return Objet(type="tool_use", id=identifiant, name=nom, input=parametres)


def reponse(blocs, stop):
    return Objet(content=blocs, stop_reason=stop,
                 usage=Objet(input_tokens=100, output_tokens=20))


def test_boucle():
    scenario = [
        # Tour 1 : une requête fausse (colonne inconnue)
        reponse([bloc_outil("t1", "executer_sql",
                            {"requete": "SELECT chiffre FROM commandes", "objectif": "essai"})],
                "tool_use"),
        # Tour 2 : l'agent se corrige et demande un graphique
        reponse([bloc_outil("t2", "creer_graphique", {
            "requete": "SELECT c.region, SUM(l.montant_ht) AS ca FROM commandes co "
                       "JOIN clients c USING (client_id) JOIN lignes_commande l USING (commande_id) "
                       "GROUP BY c.region",
            "type_graphique": "barres", "x": "region", "y": "ca", "titre": "CA par région"})],
            "tool_use"),
        # Tour 3 : réponse finale
        reponse([Objet(type="text", text="**Verdict** : l'Île-de-France domine.")], "end_turn"),
    ]
    client = FauxClient(scenario)
    res = agent.poser_question("Quelle région vend le plus ?", client=client, modele="test")

    assert res.reponse.startswith("**Verdict**")
    assert len(res.etapes) == 2
    assert res.etapes[0].erreur is not None          # l'erreur a été capturée...
    # Messages : [0] question, [1] demande d'outil, [2] résultat de l'outil
    premier_retour = res.messages[2]["content"][0]
    assert premier_retour["is_error"] is True        # ...et renvoyée à Claude
    assert res.etapes[1].graphique is not None
    assert res.tokens_entree == 300
    print("✓ Boucle de l'agent OK (erreur corrigée, graphique créé, réponse finale)")


def test_limite_etapes():
    # Un agent qui ne s'arrête jamais de demander des outils
    boucle_infinie = [
        reponse([bloc_outil(f"t{i}", "executer_sql",
                            {"requete": "SELECT 1 AS x", "objectif": "encore"})], "tool_use")
        for i in range(agent.ETAPES_MAX)
    ] + [reponse([Objet(type="text", text="Réponse forcée.")], "end_turn")]
    client = FauxClient(boucle_infinie)
    res = agent.poser_question("?", client=client, modele="test")
    assert res.reponse == "Réponse forcée."
    assert client.appels[-1]["tool_choice"] == {"type": "none"}
    assert len(client.appels) == agent.ETAPES_MAX + 1
    print(f"✓ Garde-fou OK : l'agent est forcé de conclure après {agent.ETAPES_MAX} étapes")


if __name__ == "__main__":
    test_outils()
    test_boucle()
    test_limite_etapes()
    print("\nTous les tests sont passés.")
