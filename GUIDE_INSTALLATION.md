# Guide d'installation pas à pas

Ce guide part de zéro. Compte environ 45 minutes la première fois.
Les commandes se tapent dans le **terminal** : sur Mac, l'application « Terminal » ; sur Windows, « PowerShell ».

---

## Étape 1 : installer les outils (une seule fois)

1. **Python** : télécharge la dernière version sur python.org.
   - Sur Windows, coche impérativement la case **« Add Python to PATH »** pendant l'installation.
   - Vérifie dans le terminal : `python --version` (ou `python3 --version` sur Mac). Tu dois voir « Python 3.11 » ou plus.
2. **VS Code** (code.visualstudio.com) : l'éditeur pour lire et modifier le code. Installe ensuite l'extension « Python » proposée au premier lancement.

## Étape 2 : ouvrir le projet

1. Dézippe le dossier `agent-analyste-commercial` où tu veux (par exemple dans Documents).
2. Dans VS Code : **Fichier → Ouvrir le dossier…** → choisis ce dossier.
3. Ouvre un terminal intégré : **Terminal → Nouveau terminal**. Il s'ouvre directement dans le bon dossier.

## Étape 3 : créer un environnement isolé et installer les librairies

Un « environnement virtuel » est une boîte où l'on installe les librairies de ce projet uniquement, sans toucher au reste de l'ordinateur.

**Mac :**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows :**
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Tu sais que ça marche quand `(.venv)` apparaît au début de la ligne du terminal.
À chaque nouvelle session de travail, refais seulement la 2ᵉ ligne (activation).

## Étape 4 : vérifier que tout fonctionne (gratuit, sans clé API)

```bash
python tests/test_sans_api.py
```

Résultat attendu : la base de données se crée, puis trois lignes avec ✓ et « Tous les tests sont passés ».

## Étape 5 : créer ta clé API Anthropic

La clé API est le « badge d'accès » qui permet à ton code de parler à Claude. C'est un compte séparé de ton abonnement Claude, avec une facturation à l'usage.

1. Va sur **platform.claude.com** et crée un compte (ou connecte-toi).
2. Section **Billing** : ajoute un moyen de paiement et achète un petit montant de crédits (quelques dollars suffisent largement pour tout ce projet).
3. **Mets tout de suite une limite de dépense mensuelle** (section *Limits*), par exemple 10 $. C'est ton garde-fou anti-mauvaise surprise.
4. Section **API Keys** → **Create Key** → nomme-la « agent-analyste » → copie-la (elle commence par `sk-ant-`). Elle ne sera plus jamais affichée ensuite.
5. Dans le dossier du projet, duplique le fichier `.env.example`, renomme la copie en `.env`, et colle ta clé après `ANTHROPIC_API_KEY=`.

⚠️ Ne publie jamais ta clé (ni sur GitHub, ni dans une capture d'écran, ni dans un message). Si ça arrive, supprime-la immédiatement sur la console et crée-en une autre.

## Étape 6 : premier essai en ligne de commande

```bash
python agent.py "Quelle région a le plus progressé entre 2024 et 2025 ?"
```

Tu vois défiler chaque requête SQL de l'agent, puis sa réponse et le nombre de tokens consommés. Lis bien les étapes : c'est la boucle de l'agent en direct.

## Étape 7 : lancer l'interface web

```bash
streamlit run app.py
```

Ton navigateur s'ouvre sur l'application. Clique sur une question d'exemple dans la barre latérale, puis ouvre le volet « Comment j'ai trouvé » sous la réponse. Pour arrêter : `Ctrl + C` dans le terminal.

## Étape 8 : mesurer la qualité

```bash
python tests/evaluer.py
```

L'agent répond aux questions de test du jeu de données choisi (7 pour NovaPro, 3 pour les voitures), dont on connaît la bonne réponse. Tu obtiens deux scores (justesse et conformité au format), les tokens utilisés et le coût. Relance-le après chaque modification des instructions.

## Étape 9 : publier sur GitHub

1. Sur github.com, crée un nouveau dépôt public nommé `ai-sales-analyst-agent` (sans README, le projet en a déjà un).
2. Le plus simple pour débuter : installe **GitHub Desktop**, choisis *Add existing repository* → ton dossier → *Publish repository*.
3. **Avant de publier, vérifie que `.env` n'apparaît pas** dans la liste des fichiers envoyés. Le fichier `.gitignore` est là pour ça, mais contrôle quand même.

## Étape 10 (optionnelle) : mettre l'application en ligne

Streamlit Community Cloud héberge gratuitement les applications Streamlit publiques.

1. Va sur **share.streamlit.io** et connecte-toi avec GitHub.
2. **Create app** → choisis ton dépôt, la branche `main` et le fichier `app.py`.
3. Deux options pour la clé :
   - **Sans clé dans l'application** (recommandé) : chaque visiteur saisit sa propre clé dans la barre latérale. Pour les recruteurs, ajoute plutôt une **vidéo ou un GIF de démonstration** dans le README.
   - **Avec ta clé** : *Advanced settings → Secrets*, puis ajoute la ligne `ANTHROPIC_API_KEY = "sk-ant-..."`. Attention : n'importe quel visiteur consommera alors tes crédits. Ne le fais qu'avec une limite de dépense basse.

**Mon conseil :** une démonstration vidéo de 60 secondes dans le README vaut mieux qu'une application en ligne. Un recruteur la regarde vraiment, alors qu'il ne testera presque jamais l'application lui-même.

## Étape 11 : utiliser le jeu de données « voitures » (exercice 7)

1. Place le fichier `car_prices.csv` dans le dossier `data/brut/` (crée le dossier `brut` s'il n'existe pas).
2. Lance le nettoyage : `python data/preparer_voitures.py`. Compte environ 10 à 30 secondes. La base `data/voitures.db` est créée (environ 150 Mo).
3. Complète le fichier `contextes/voitures.md` : remplace chaque `[À COMPLÉTER …]`.
4. Dans `.env`, ajoute la ligne `JEU_DE_DONNEES=voitures`.
5. Relance l'application : `streamlit run app.py`. Les questions d'exemple changent automatiquement.

Pour revenir aux données NovaPro, mets un `#` devant la ligne `JEU_DE_DONNEES` dans `.env`.

⚠️ La base voitures (150 Mo) et le CSV (88 Mo) ne vont pas sur GitHub : ils sont exclus par `.gitignore`. Dans le README, indique simplement d'où vient le fichier (Kaggle, *Vehicle Sales Data*) et comment lancer le script de préparation.

---

## En cas de problème

| Message | Cause probable | Solution |
|---|---|---|
| `python: command not found` | Python absent du PATH | Essaie `python3`, ou réinstalle en cochant « Add to PATH » |
| `ModuleNotFoundError` | Environnement virtuel non activé | Refais la ligne `activate` de l'étape 3 |
| `AuthenticationError` | Clé absente ou mal copiée | Vérifie le fichier `.env` (pas d'espace, pas de guillemets) |
| Erreur de crédit ou de facturation | Crédits épuisés | Recharge sur platform.claude.com |

Si tu bloques, envoie-moi le message d'erreur complet (sans ta clé API).
