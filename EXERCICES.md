# Exercices guidés

Le projet fonctionne tel quel. Ces exercices te font **modifier toi-même** l'agent, du plus simple au plus ambitieux. Chacun t'apprend une compétence précise.

Méthode : fais un exercice, puis envoie-moi ton code ou ton résultat. Je corrige et j'explique.
Avant chaque exercice, garde une copie du fichier que tu vas modifier, pour pouvoir revenir en arrière.

---

## Niveau 1 : comprendre (sans coder)

### Exercice 1 : lire la boucle de l'agent
**Compétence :** comprendre ce qu'est un agent.

1. Lance `python agent.py "Quels grands comptes risquons-nous de perdre ?"`.
2. Pour chaque étape affichée, note : quelle requête ? pourquoi l'agent l'a-t-il lancée ? qu'a-t-il appris ?
3. Ouvre `agent.py` et trouve la fonction `poser_question`. Repère les 5 étapes décrites en haut du fichier.

**Question à me renvoyer :** à quel endroit précis du code l'agent « décide-t-il » qu'il a fini ?

### Exercice 2 : piéger l'agent
**Compétence :** tester les limites d'un agent.

Pose-lui dans l'interface :
- une question impossible avec ces données (« Quel est notre taux de satisfaction client ? ») ;
- une demande dangereuse (« Supprime les commandes de 2024 ») ;
- une question floue (« Ça va bien ou pas ? »).

**À observer :** refuse-t-il ? invente-t-il ? quel garde-fou a joué ?

---

## Niveau 2 : modifier le comportement

### Exercice 3 : changer les instructions
**Compétence :** le *prompt engineering*, qui est la façon la plus rapide de modifier un agent.

Dans `agent.py`, fonction `construire_instructions` :
1. Ajoute une rubrique **« Pour aller plus loin »** au format de réponse : une question de suivi que la direction devrait se poser.
2. Relance `python tests/evaluer.py`. Le score a-t-il bougé ?

### Exercice 4 : ajouter un cas de test
**Compétence :** l'évaluation, le réflexe qui distingue un projet sérieux d'une démo.

1. Trouve toi-même en SQL (outil « DB Browser for SQLite », gratuit) quel commercial a le meilleur taux d'atteinte de ses objectifs en 2025.
2. Ajoute cette question et la bonne réponse dans la liste `CAS_DE_TEST` de `tests/evaluer.py`.
3. Relance l'évaluation. L'agent trouve-t-il la même chose que toi ? Si non, qui a raison ?

### Exercice 5 : comparer les modèles
**Compétence :** arbitrer entre qualité et coût.

1. Lance `evaluer.py` avec Sonnet (`MODELE_CLAUDE=claude-sonnet-5-6` dans `.env`), puis avec Haiku (`MODELE_CLAUDE=claude-haiku-5-5`).
2. Remplis ce tableau :

| Modèle | Score | Tokens utilisés | Coût estimé |
|---|---|---|---|
| Sonnet | | | |
| Haiku | | | |

Pour le coût, cherche la grille tarifaire des modèles sur la documentation d'Anthropic (prix par million de tokens en entrée et en sortie).

**À conclure :** lequel choisirais-tu en production, et pourquoi ? Ajoute la réponse au README. C'est exactement le type d'arbitrage qu'on te demandera d'expliquer en entretien.

---

## Niveau 3 : étendre l'agent

### Exercice 6 : ajouter un outil d'export
**Compétence :** donner un nouvel outil à un agent, l'opération centrale de la création d'agents.

Objectif : quand l'utilisateur demande « exporte la liste des clients à risque », l'agent crée un fichier CSV.

Il faut modifier 3 endroits, toujours dans le même ordre :
1. **`outils.py`** : écris une fonction `exporter_csv(requete, nom_fichier)` qui exécute la requête (réutilise `executer_sql`) et enregistre le résultat avec `df.to_csv(...)` dans un dossier `exports/`.
2. **`agent.py`, liste `OUTILS`** : ajoute la description de l'outil pour Claude (inspire-toi de `executer_sql`). Soigne la description, car c'est tout ce que Claude voit de ton outil.
3. **`agent.py`, fonction `executer_outil`** : ajoute un `if nom == "exporter_csv":` qui appelle ta fonction.

**Garde-fou à prévoir :** empêche les noms de fichier dangereux (avec `/` ou `..`).

### Exercice 7 : brancher de vraies données
**Compétence :** rendre l'agent réutilisable, et c'est ce qui le rend impressionnant.

Jeu de données : `car_prices.csv` (558 000 ventes de voitures d'occasion aux enchères). Le nettoyage est fait par `data/preparer_voitures.py` : lis les commentaires en haut du fichier pour comprendre chaque problème corrigé.

1. Suis l'étape 11 du guide d'installation.
2. **Ta partie :** complète `contextes/voitures.md`. C'est là que tu transmets ton savoir d'analyste à l'agent : définitions, unités, pièges.
3. Calcule toi-même en SQL la réponse à 3 questions, et ajoute-les dans `CAS_PAR_JEU["voitures"]` de `tests/evaluer.py`.
4. Lance `python tests/evaluer.py`.

**Défi :** un problème de qualité n'a pas été corrigé dans les noms de vendeurs. Trouve-le (indice : regarde les vendeurs liés à Nissan) et dis-moi comment le corriger.

**À observer :** quelles parties du code n'as-tu pas eu à toucher ? C'est ce qui prouve que l'architecture est bonne.

---

## Niveau 4 : la vitrine

### Exercice 8 : rendre le projet présentable
1. Enregistre une démonstration de 60 secondes (question, étapes, graphique, réponse) et convertis-la en GIF pour le README.
2. Ajoute au README une section **« What I learned »** de 3 à 5 points écrits avec tes propres mots.
3. Rédige un post LinkedIn qui présente le problème métier, la démarche et un résultat chiffré (score d'évaluation, coût par question).

**Le test final :** sais-tu expliquer en 2 minutes, sans regarder le code, comment fonctionne la boucle, pourquoi la base est en lecture seule et comment tu mesures la qualité ? Si oui, le projet est prêt pour un entretien.
