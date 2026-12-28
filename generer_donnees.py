"""
generer_donnees.py
------------------
Crée une base de données SQLite FICTIVE pour l'entreprise imaginaire
"NovaPro Solutions", qui vend des logiciels, du matériel, des services
et des formations à d'autres entreprises (B2B) partout en France.

Pourquoi des données fictives ?
- Pas de problème de confidentialité : on peut tout publier sur GitHub.
- On contrôle les "histoires" cachées dans les données, donc on peut
  vérifier que l'agent les retrouve bien (c'est notre jeu de test).

Histoires cachées dans les données (ne pas les dire à l'agent !) :
  1. Saisonnalité : pic de ventes en novembre-décembre, creux en août.
  2. La région Hauts-de-France recule nettement en 2025.
  3. Un commercial accorde des remises très élevées : beaucoup de chiffre
     d'affaires, mais une marge faible.
  4. La catégorie "Services" progresse fortement en 2025.
  5. Plusieurs grands comptes n'ont plus rien commandé au 2e semestre 2025
     (risque de perte de clients, ou "churn").
  6. Le canal "Web" prend de plus en plus de place.

Lancement :  python data/generer_donnees.py
Résultat :   le fichier data/novapro.db
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

# La "graine" rend le hasard reproductible : chaque lancement
# produit exactement les mêmes données.
random.seed(42)

DOSSIER = Path(__file__).parent
CHEMIN_BASE = DOSSIER / "novapro.db"

# ---------------------------------------------------------------------------
# 1. Les données de référence
# ---------------------------------------------------------------------------

REGIONS = [
    "Île-de-France",
    "Auvergne-Rhône-Alpes",
    "Hauts-de-France",
    "Provence-Alpes-Côte d'Azur",
    "Nouvelle-Aquitaine",
    "Occitanie",
    "Grand Est",
]

# (id, nom, région, date d'embauche, équipe)
COMMERCIAUX = [
    (1, "Claire Dubois", "Île-de-France", "2019-03-01", "Grands comptes"),
    (2, "Julien Morel", "Île-de-France", "2021-09-15", "PME"),
    (3, "Sofia Benali", "Auvergne-Rhône-Alpes", "2020-01-06", "Grands comptes"),
    (4, "Thomas Leroy", "Auvergne-Rhône-Alpes", "2022-05-02", "PME"),
    (5, "Nadia Faure", "Hauts-de-France", "2018-11-12", "Grands comptes"),
    (6, "Hugo Lambert", "Hauts-de-France", "2023-02-01", "PME"),
    (7, "Camille Roux", "Provence-Alpes-Côte d'Azur", "2020-06-08", "PME"),
    (8, "Mehdi Garnier", "Nouvelle-Aquitaine", "2021-04-19", "PME"),
    (9, "Léa Fontaine", "Occitanie", "2022-10-03", "PME"),
    (10, "Antoine Mercier", "Grand Est", "2019-07-22", "Grands comptes"),
    (11, "Inès Chevalier", "Grand Est", "2024-01-08", "PME"),
    (12, "Paul Girard", "Provence-Alpes-Côte d'Azur", "2023-09-11", "Grands comptes"),
]

# Le commercial qui "brade" ses prix (histoire n°2... pardon, n°3)
COMMERCIAL_REMISES_FORTES = 2  # Julien Morel

# (id, nom, catégorie, prix catalogue HT, coût unitaire)
PRODUITS = [
    (1, "NovaCRM - licence annuelle", "Logiciels", 1200, 240),
    (2, "NovaERP - licence annuelle", "Logiciels", 4800, 960),
    (3, "NovaBI - licence annuelle", "Logiciels", 2400, 480),
    (4, "Module RH", "Logiciels", 900, 180),
    (5, "Poste de travail Pro", "Matériel", 1100, 780),
    (6, "Serveur rack S2", "Matériel", 6500, 4900),
    (7, "Pack réseau entreprise", "Matériel", 2300, 1650),
    (8, "Écran 27 pouces", "Matériel", 320, 230),
    (9, "Intégration sur mesure (jour)", "Services", 950, 450),
    (10, "Support premium annuel", "Services", 3000, 1200),
    (11, "Audit infrastructure", "Services", 4500, 2100),
    (12, "Migration de données", "Services", 7000, 3300),
    (13, "Formation utilisateurs (jour)", "Formation", 1400, 500),
    (14, "Formation administrateurs (jour)", "Formation", 1900, 700),
]

SECTEURS = ["Industrie", "Santé", "Commerce", "BTP", "Transport",
            "Services financiers", "Agroalimentaire", "Éducation"]

CANAUX = ["Terrain", "Téléphone", "Web", "Partenaire"]

# Morceaux de noms pour fabriquer des entreprises fictives
PREFIXES = ["Atlas", "Boréal", "Cobalt", "Delta", "Éclat", "Futura", "Granit",
            "Horizon", "Iris", "Jade", "Kairos", "Lumen", "Méridien", "Nexa",
            "Orion", "Pivot", "Quartz", "Rivage", "Sirius", "Tellus", "Ulysse",
            "Vertigo", "Zénith", "Alto", "Brio", "Céleste", "Dune", "Opale"]
SUFFIXES = ["Industries", "Santé", "Logistique", "Conseil", "Distribution",
            "Bâtiment", "Transports", "Finance", "Alimentaire", "Formation",
            "Technologies", "Services", "Groupe", "Énergie"]

DEBUT = date(2024, 1, 1)
FIN = date(2025, 12, 31)


# ---------------------------------------------------------------------------
# 2. Fonctions qui fabriquent les tables
# ---------------------------------------------------------------------------

def creer_clients(nb=320):
    """Fabrique une liste de clients fictifs avec un nom unique."""
    clients = []
    noms_utilises = set()
    for client_id in range(1, nb + 1):
        nom = f"{random.choice(PREFIXES)} {random.choice(SUFFIXES)}"
        while nom in noms_utilises:
            nom = f"{random.choice(PREFIXES)} {random.choice(SUFFIXES)} {random.randint(2, 99)}"
        noms_utilises.add(nom)

        # Répartition réaliste : beaucoup de PME, peu de grands comptes
        segment = random.choices(["PME", "ETI", "Grand compte"],
                                 weights=[65, 25, 10])[0]
        # L'Île-de-France pèse plus lourd que les autres régions
        region = random.choices(REGIONS, weights=[30, 15, 13, 11, 11, 10, 10])[0]
        clients.append((client_id, nom, segment, random.choice(SECTEURS), region))
    return clients


def commercial_pour(region, segment):
    """Choisit le commercial qui suit un client selon sa région et son segment."""
    equipe = "Grands comptes" if segment in ("Grand compte", "ETI") else "PME"
    candidats = [c for c in COMMERCIAUX if c[2] == region and c[4] == equipe]
    if not candidats:  # pas de commercial de cette équipe dans la région
        candidats = [c for c in COMMERCIAUX if c[2] == region]
    return random.choice(candidats)[0]


def facteur_saison(mois):
    """Histoire n°1 : coefficient appliqué selon le mois de l'année."""
    return {1: 0.85, 2: 0.9, 3: 1.05, 4: 1.0, 5: 0.95, 6: 1.1,
            7: 0.8, 8: 0.5, 9: 1.05, 10: 1.1, 11: 1.35, 12: 1.45}[mois]


def creer_commandes(clients):
    """Génère les commandes et leurs lignes, jour par jour."""
    commandes, lignes = [], []
    commande_id, ligne_id = 1, 1

    # Histoire n°5 : quelques grands comptes arrêtent de commander mi-2025
    grands_comptes = [c[0] for c in clients if c[2] == "Grand compte"]
    clients_perdus = set(random.sample(grands_comptes, k=min(6, len(grands_comptes))))

    # Le commercial de chaque client est fixé une fois pour toutes
    commercial_du_client = {c[0]: commercial_pour(c[4], c[2]) for c in clients}

    jour = DEBUT
    while jour <= FIN:
        if jour.weekday() < 5:  # pas de commandes le week-end
            nb_commandes = random.gauss(11, 3) * facteur_saison(jour.month)
            if jour.year == 2025:
                nb_commandes *= 1.08  # légère croissance générale en 2025

            for _ in range(max(0, round(nb_commandes))):
                client = random.choice(clients)
                client_id, _, segment, _, region = client

                # Histoire n°2 : les Hauts-de-France décrochent en 2025
                if region == "Hauts-de-France" and jour.year == 2025:
                    if random.random() < 0.35:
                        continue
                # Histoire n°5 : clients perdus au 2e semestre 2025
                if client_id in clients_perdus and jour >= date(2025, 7, 1):
                    continue

                # Histoire n°6 : le Web progresse au fil du temps
                progression = (jour - DEBUT).days / (FIN - DEBUT).days
                canal = random.choices(
                    CANAUX,
                    weights=[45 - 15 * progression, 25 - 5 * progression,
                             15 + 22 * progression, 15],
                )[0]

                commercial_id = commercial_du_client[client_id]
                commandes.append((commande_id, jour.isoformat(), client_id,
                                  commercial_id, canal))

                # Chaque commande contient 1 à 4 produits différents
                nb_lignes = random.choices([1, 2, 3, 4], weights=[45, 30, 17, 8])[0]
                for produit in random.sample(PRODUITS, k=nb_lignes):
                    produit_id, _, categorie, prix, cout = produit

                    # Histoire n°4 : les Services décollent en 2025
                    if categorie == "Services" and jour.year == 2024 and random.random() < 0.4:
                        continue

                    # Les grands clients achètent en plus grande quantité
                    base_qte = {"PME": 2, "ETI": 5, "Grand compte": 12}[segment]
                    if categorie in ("Services", "Formation"):
                        base_qte = max(1, base_qte // 2)
                    quantite = max(1, round(random.expovariate(1 / base_qte)))

                    # Histoire n°3 : Julien Morel accorde de grosses remises
                    if commercial_id == COMMERCIAL_REMISES_FORTES:
                        remise = round(random.uniform(15, 30), 1)
                        quantite = round(quantite * 1.3) + 1  # mais il vend beaucoup
                    else:
                        remise = round(max(0, random.gauss(7, 4)), 1)

                    prix_unitaire = prix
                    montant_ht = round(quantite * prix_unitaire * (1 - remise / 100), 2)
                    marge = round(montant_ht - quantite * cout, 2)
                    lignes.append((ligne_id, commande_id, produit_id, quantite,
                                   prix_unitaire, remise, montant_ht, marge))
                    ligne_id += 1

                commande_id += 1
        jour += timedelta(days=1)

    # On retire les commandes restées sans aucune ligne
    ids_avec_lignes = {l[1] for l in lignes}
    commandes = [c for c in commandes if c[0] in ids_avec_lignes]
    return commandes, lignes


def creer_objectifs(lignes, commandes):
    """Objectifs mensuels de chiffre d'affaires par commercial.

    On les fixe à partir du réalisé de l'année précédente, comme
    beaucoup d'entreprises le font, avec un peu d'aléatoire.
    """
    commande_info = {c[0]: (c[1][:7], c[3]) for c in commandes}  # mois, commercial
    ca = {}
    for l in lignes:
        mois, commercial_id = commande_info[l[1]]
        ca[(commercial_id, mois)] = ca.get((commercial_id, mois), 0) + l[6]

    objectifs = []
    for commercial_id, *_ in COMMERCIAUX:
        for annee in (2024, 2025):
            for m in range(1, 13):
                mois = f"{annee}-{m:02d}"
                base = ca.get((commercial_id, f"2024-{m:02d}"), 50000)
                if annee == 2025:
                    base *= 1.10  # la direction demande +10 % en 2025
                objectif = round(base * random.uniform(0.95, 1.10), -2)
                objectifs.append((commercial_id, mois, objectif))
    return objectifs


# ---------------------------------------------------------------------------
# 3. Écriture dans la base SQLite
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE commerciaux (
    commercial_id   INTEGER PRIMARY KEY,
    nom             TEXT NOT NULL,
    region          TEXT NOT NULL,
    date_embauche   TEXT NOT NULL,   -- format AAAA-MM-JJ
    equipe          TEXT NOT NULL    -- 'Grands comptes' ou 'PME'
);

CREATE TABLE clients (
    client_id   INTEGER PRIMARY KEY,
    nom         TEXT NOT NULL,
    segment     TEXT NOT NULL,       -- 'PME', 'ETI' ou 'Grand compte'
    secteur     TEXT NOT NULL,
    region      TEXT NOT NULL
);

CREATE TABLE produits (
    produit_id      INTEGER PRIMARY KEY,
    nom             TEXT NOT NULL,
    categorie       TEXT NOT NULL,   -- 'Logiciels', 'Matériel', 'Services', 'Formation'
    prix_catalogue  REAL NOT NULL,   -- prix unitaire HT avant remise, en euros
    cout_unitaire   REAL NOT NULL    -- coût de revient unitaire, en euros
);

CREATE TABLE commandes (
    commande_id     INTEGER PRIMARY KEY,
    date_commande   TEXT NOT NULL,   -- format AAAA-MM-JJ
    client_id       INTEGER NOT NULL REFERENCES clients(client_id),
    commercial_id   INTEGER NOT NULL REFERENCES commerciaux(commercial_id),
    canal           TEXT NOT NULL    -- 'Terrain', 'Téléphone', 'Web', 'Partenaire'
);

CREATE TABLE lignes_commande (
    ligne_id        INTEGER PRIMARY KEY,
    commande_id     INTEGER NOT NULL REFERENCES commandes(commande_id),
    produit_id      INTEGER NOT NULL REFERENCES produits(produit_id),
    quantite        INTEGER NOT NULL,
    prix_unitaire   REAL NOT NULL,   -- prix catalogue au moment de la vente
    remise_pct      REAL NOT NULL,   -- remise accordée, en % (ex. 12.5)
    montant_ht      REAL NOT NULL,   -- chiffre d'affaires HT après remise
    marge           REAL NOT NULL    -- montant_ht - quantite * cout_unitaire
);

CREATE TABLE objectifs (
    commercial_id   INTEGER NOT NULL REFERENCES commerciaux(commercial_id),
    mois            TEXT NOT NULL,   -- format AAAA-MM
    objectif_ca     REAL NOT NULL,   -- objectif de chiffre d'affaires HT du mois
    PRIMARY KEY (commercial_id, mois)
);
"""


def main():
    if CHEMIN_BASE.exists():
        CHEMIN_BASE.unlink()  # on repart de zéro à chaque lancement

    clients = creer_clients()
    commandes, lignes = creer_commandes(clients)
    objectifs = creer_objectifs(lignes, commandes)

    con = sqlite3.connect(CHEMIN_BASE)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO commerciaux VALUES (?,?,?,?,?)", COMMERCIAUX)
    con.executemany("INSERT INTO clients VALUES (?,?,?,?,?)", clients)
    con.executemany("INSERT INTO produits VALUES (?,?,?,?,?)", PRODUITS)
    con.executemany("INSERT INTO commandes VALUES (?,?,?,?,?)", commandes)
    con.executemany("INSERT INTO lignes_commande VALUES (?,?,?,?,?,?,?,?)", lignes)
    con.executemany("INSERT INTO objectifs VALUES (?,?,?)", objectifs)
    con.commit()
    con.close()

    print(f"Base créée : {CHEMIN_BASE}")
    print(f"  {len(clients)} clients, {len(commandes)} commandes, "
          f"{len(lignes)} lignes de commande, {len(objectifs)} objectifs mensuels")


if __name__ == "__main__":
    main()
