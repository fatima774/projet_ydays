# data/

Jeu de prompts en français étiquetés « sensible / pas sensible », notebooks d'analyse et modèle de classification.

- Uniquement des **données inventées** : aucune vraie donnée personnelle.
- Les fichiers lourds (`data/raw/`, modèles `.joblib`) ne sont pas envoyés sur GitHub.

**Responsables :** Elias, Imad, Nolan.

## Contenu

| Fichier | Auteur | Contenu |
|---|---|---|
| `prompts_v1.csv` | Nolan | 150 prompts français étiquetés (guide : `docs/guide-annotation.md`) |
| `prompts_v2.csv` | Nolan | 500 prompts étiquetés : les 150 de v1 + 350 nouveaux, 36 % de pièges (`docs/prompts_v2.md`) |
| `baseline.py` | Nolan | Baseline TF-IDF + régression logistique : mesure avant / après et modèle final `modele_baseline.joblib` |
| `scripts/generer_prompts_v2.py` | Nolan | Fabrique `prompts_v2.csv` (modèles de phrases + données inventées à clés de contrôle valides) |
| `presidio_test.ipynb` | Imad | Test de Presidio sur les prompts, comparaison avec les règles M1, métriques |
| `types_donnees_v1.csv` | Imad | Types de données attendus dans chaque prompt de `prompts_v1.csv` (pour le rappel critique) |
| `scripts/presidio_detector.py` | Imad | Configuration de Presidio en français (spaCy `fr_core_news_lg`) + reconnaisseurs IBAN FR, NIR, SIRET, téléphone FR |
| `scripts/evaluer_prompts.py` | Imad | Mesure de `detect()` sur les 150 prompts : rappel, rappel critique, fausses alertes, temps (avec et sans Presidio) |
| `tests/test_presidio_fr.py` | Imad | Tests des reconnaisseurs français (`python -m pytest data/tests`) |
| `scripts/preparer_dataset.py` | Imad | Téléchargement des exemples français d'AI4Privacy et échantillonnage |
| `scripts/evaluer_presidio.py` | Imad | Évaluation de Presidio sur l'échantillon AI4Privacy (`--natif` : sans reconnaisseurs FR) |
| `scripts/m1_source.py` | Imad | Charge les règles M1 d'Aloïs (`rules/`, ou branche `cyber` si pas encore fusionnée) |
| `resultats/` | Imad, Nolan | Tableaux de résultats (AI4Privacy, prompts, `baseline_avant_apres.csv`), sans aucune valeur en clair |

Synthèse : `docs/choix-modele-metriques.md` et `docs/analyse-dataset-ai4privacy.md`.

## Installer l'environnement

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r data\requirements.txt
.\.venv\Scripts\python -m spacy download fr_core_news_lg
```

Puis lancer les mesures :

```powershell
.\.venv\Scripts\python -m pytest data\tests
.\.venv\Scripts\python data\scripts\evaluer_prompts.py --repetitions 3
```

`data/presidio_test.ipynb` contient l'analyse du 12/11. Il lit les anciennes colonnes de `prompts_v1.csv` (`texte`, `types_donnees`) et ne tourne plus sur la version actuelle : utiliser `evaluer_prompts.py`.

## Modèle baseline (Nolan)

```powershell
.\.venv\Scripts\python data\baseline.py                       # mesures avant / après + data\modele_baseline.joblib
.\.venv\Scripts\python data\scripts\generer_prompts_v2.py     # seulement pour refaire prompts_v2.csv
```

Le modèle n'est pas envoyé sur GitHub : chacun le recrée avec `baseline.py`. Pour l'utiliser dans `detect()`, voir `docs/detect.md` (option `CYBERSENTINEL_MODELE`).
