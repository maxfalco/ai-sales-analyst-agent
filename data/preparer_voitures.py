"""
preparer_voitures.py
--------------------
Nettoie le fichier car_prices.csv (ventes de voitures d'occasion aux enchères
aux États-Unis et au Canada, fin 2014 - mi-2015) et le charge dans une base
SQLite utilisable par l'agent : data/voitures.db

Pourquoi un script de nettoyage ?
Les données réelles sont "sales". Sans nettoyage, l'agent ferait des calculs
faux sans le savoir. Problèmes trouvés en explorant le fichier :

  1. 26 lignes décalées d'une colonne (la carrosserie se retrouve dans
     "transmission", l'État est vide...) -> supprimées.
  2. Dates au format "Tue Dec 16 2014 12:30:00 GMT-0800 (PST)", que SQLite
     ne sait pas trier -> converties en "2014-12-16".
  3. Majuscules incohérentes : "Sedan" et "sedan", "Ford" et "ford" seraient
     comptés comme deux catégories différentes -> harmonisées.
  4. L'état du véhicule ("condition") mélange deux échelles : 1 à 5 pour
     certaines ventes, 10 à 49 pour d'autres -> tout ramené sur 10 à 50.
  5. Compteurs à 999 999 km (valeur bidon) -> remplacés par "inconnu" (NULL).
  6. Couleur "—" -> remplacée par "inconnu" (NULL).
  7. Prix ou cotes inférieurs à 100 $ (erreurs de saisie) -> lignes supprimées.
  8. Un même vendeur écrit de plusieurs façons (tiret ou espace, espaces
     doubles) -> noms harmonisés.

Lancement :  python data/preparer_voitures.py
(le fichier car_prices.csv doit être dans data/brut/)
"""

import sqlite3
from pathlib import Path

import pandas as pd

DOSSIER = Path(__file__).parent
CSV = DOSSIER / "brut" / "car_prices.csv"
BASE = DOSSIER / "voitures.db"

# Schéma documenté : les commentaires "--" sont lus par l'agent.
# Ils lui expliquent le sens de chaque colonne, l'unité et le format.
SCHEMA = """
CREATE TABLE ventes (
    vente_id        INTEGER PRIMARY KEY,
    date_vente      TEXT,     -- format AAAA-MM-JJ (de 2014-12 à 2015-07, quelques ventes début 2014)
    mois_vente      TEXT,     -- format AAAA-MM, pratique pour les GROUP BY
    annee_modele    INTEGER,  -- année du modèle du véhicule (ex. 2012)
    age_vehicule    INTEGER,  -- âge au moment de la vente, en années (année de vente - année modèle)
    marque          TEXT,     -- ex. 'Ford', 'Toyota', 'BMW'
    modele          TEXT,     -- ex. 'Fusion', 'Camry'
    finition        TEXT,     -- version / trim, ex. 'SE', 'LX'
    carrosserie     TEXT,     -- en minuscules : 'sedan', 'suv', 'hatchback', 'minivan'...
    transmission    TEXT,     -- 'automatic' ou 'manual' (NULL si inconnue)
    vin             TEXT,     -- numéro d'identification du véhicule ; un même VIN peut être vendu plusieurs fois
    etat_region     TEXT,     -- code de l'État américain ou de la province canadienne, en minuscules ('ca', 'fl', 'on'...)
    pays            TEXT,     -- 'États-Unis' ou 'Canada'
    note_etat       REAL,     -- état du véhicule noté de 10 (mauvais) à 50 (excellent)
    kilometrage_mi  REAL,     -- compteur en MILES (pas en km) ; NULL si inconnu
    couleur         TEXT,     -- couleur extérieure, en minuscules
    interieur       TEXT,     -- couleur intérieure, en minuscules
    vendeur         TEXT,     -- entreprise qui vend le véhicule (loueurs, banques, concessionnaires...)
    cote_mmr        REAL,     -- valeur de marché estimée du véhicule (Manheim Market Report), en dollars US
    prix_vente      REAL,     -- prix auquel le véhicule a été adjugé, en dollars US
    ecart_cote      REAL      -- prix_vente - cote_mmr : positif = vendu au-dessus de la cote
);
"""

PROVINCES_CANADA = {"ab", "bc", "mb", "nb", "nl", "ns", "on", "pe", "qc", "sk"}


def harmoniser(serie: pd.Series) -> pd.Series:
    """Pour chaque valeur, garde l'orthographe la plus fréquente.

    'ford' et 'Ford' -> 'Ford' partout (car 'Ford' est la plus courante).
    """
    cle = serie.str.strip().str.lower()
    plus_frequente = (pd.DataFrame({"cle": cle, "valeur": serie.str.strip()})
                      .dropna()
                      .groupby("cle")["valeur"]
                      .agg(lambda v: v.value_counts().index[0]))
    return cle.map(plus_frequente)


def main():
    print("Lecture du fichier (environ 560 000 lignes, patience)…")
    df = pd.read_csv(CSV)
    depart = len(df)
    print(f"  {depart} lignes lues")

    # 1. Lignes décalées : leur code d'État ne fait pas 2 lettres
    df = df[df["state"].str.len() == 2]

    # 2. Dates : on garde "Dec 16 2014" et on le convertit
    dates = pd.to_datetime(df["saledate"].str[4:15], format="%b %d %Y", errors="coerce")
    df = df.assign(date_vente=dates.dt.strftime("%Y-%m-%d"),
                   mois_vente=dates.dt.strftime("%Y-%m"))

    # 7. Lignes sans date, sans prix ou avec des montants aberrants
    df = df.dropna(subset=["date_vente", "sellingprice", "mmr"])
    df = df[(df["sellingprice"] >= 100) & (df["mmr"] >= 100)]

    # 3. Majuscules
    df["make"] = harmoniser(df["make"])
    df["model"] = harmoniser(df["model"])
    for col in ("body", "transmission", "color", "interior", "seller"):
        df[col] = df[col].str.strip().str.lower()

    # 8. Vendeurs : une même entreprise écrite de plusieurs façons
    #    ("nissan-infiniti lt" / "nissan infiniti lt", "kia motors america  inc")
    df["seller"] = df["seller"].str.replace("-", " ", regex=False)       # tiret -> espace
    df["seller"] = df["seller"].str.replace(r"\s+", " ", regex=True)     # plusieurs espaces -> un seul

    # 4. Deux échelles de note : 1-5 devient 10-50
    df["condition"] = df["condition"].where(df["condition"] > 5, df["condition"] * 10)

    # 5 et 6. Valeurs bidon -> inconnu
    df.loc[df["odometer"] >= 999_999, "odometer"] = None
    df.loc[df["color"] == "—", "color"] = None
    df.loc[df["interior"] == "—", "interior"] = None

    # Colonnes calculées, utiles pour l'analyse
    annee_vente = df["date_vente"].str[:4].astype(int)
    df["age_vehicule"] = annee_vente - df["year"]
    df["pays"] = df["state"].map(lambda s: "Canada" if s in PROVINCES_CANADA else "États-Unis")
    df["ecart_cote"] = df["sellingprice"] - df["mmr"]

    # Noms de colonnes en français, dans l'ordre du schéma
    df = df.rename(columns={
        "year": "annee_modele", "make": "marque", "model": "modele", "trim": "finition",
        "body": "carrosserie", "state": "etat_region", "condition": "note_etat",
        "odometer": "kilometrage_mi", "color": "couleur", "interior": "interieur",
        "seller": "vendeur", "mmr": "cote_mmr", "sellingprice": "prix_vente",
    })
    colonnes = ["date_vente", "mois_vente", "annee_modele", "age_vehicule", "marque",
                "modele", "finition", "carrosserie", "transmission", "vin", "etat_region",
                "pays", "note_etat", "kilometrage_mi", "couleur", "interieur", "vendeur",
                "cote_mmr", "prix_vente", "ecart_cote"]
    df = df[colonnes]

    # Écriture dans SQLite
    if BASE.exists():
        BASE.unlink()
    con = sqlite3.connect(BASE)
    con.executescript(SCHEMA)
    df.to_sql("ventes", con, if_exists="append", index=False)

    # Index : ils accélèrent les filtres et regroupements les plus fréquents
    for col in ("date_vente", "mois_vente", "marque", "etat_region", "vendeur", "carrosserie"):
        con.execute(f"CREATE INDEX idx_{col} ON ventes({col})")
    con.commit()
    con.close()

    print(f"  {depart - len(df)} lignes écartées au nettoyage, {len(df)} conservées")
    print(f"Base créée : {BASE}")


if __name__ == "__main__":
    main()
