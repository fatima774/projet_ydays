"""CyberSentinel — baseline TF-IDF + régression logistique (Nolan).

Apprend l'étiquette principale d'un prompt (guide d'annotation d'Elias : non_sensible,
identite, finance, sante, secret_technique, donnees_clients).

Carte S3 · 23 : réentraînement sur les 500 prompts de data/prompts_v2.csv.
Le modèle (creer_modele) est le même qu'en séance 2 : seules les données changent.

Mesures affichées (le modèle ne voit jamais les prompts sur lesquels il est noté) :
  1. AVANT : validation croisée 5 plis sur les 150 prompts de prompts_v1.csv (séance 2).
  2. APRÈS : entraîné sur les 350 nouveaux prompts, testé sur les 150 de prompts_v1.csv,
     qui restent le jeu de test de référence (docs/choix-modele-metriques.md).
  3. APRÈS : validation croisée 5 plis sur les 500 prompts.
  4. Règles M1 + modèle sur les 150, comme dans detect() (seuil SEUIL_MODELE), sans Presidio
     pour avoir la même mesure sur tous les PC (avec Presidio : data/scripts/evaluer_prompts.py).
Puis le modèle final est entraîné sur les 500 prompts et enregistré dans
data/modele_baseline.joblib, que detection/detect.py charge si l'option est activée.

Les chiffres sont aussi écrits dans data/resultats/baseline_avant_apres.csv (aucune valeur en clair).

Installation : pip install scikit-learn pandas joblib pyyaml
Lancement    : python data/baseline.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline, make_union

DOSSIER = Path(__file__).resolve().parent
RACINE = DOSSIER.parent
CSV_V1 = DOSSIER / "prompts_v1.csv"   # 150 prompts, jeu de test de référence
CSV_V2 = DOSSIER / "prompts_v2.csv"   # 500 prompts (les 150 de v1 + 350 nouveaux)
SORTIE = DOSSIER / "modele_baseline.joblib"
RESULTATS = DOSSIER / "resultats" / "baseline_avant_apres.csv"
CATEGORIES = ["identite", "finance", "sante", "secret_technique", "donnees_clients"]


def creer_modele():
    mots = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True)
    caracteres = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    return make_pipeline(
        make_union(mots, caracteres),
        LogisticRegression(max_iter=3000, class_weight="balanced", C=10),
    )


def lire(chemin: Path) -> pd.DataFrame:
    return pd.read_csv(chemin, encoding="utf-8-sig", keep_default_na=False)


def mesurer(nom: str, df: pd.DataFrame, alerte) -> dict:
    """Rappel, fausses alertes et pièges déclenchés, au niveau du prompt."""
    alerte = pd.Series(list(alerte), index=df.index).astype(bool)
    sensible = df["sensible"].astype(int) == 1
    piege = df["piege"].astype(int) == 1
    ligne = {
        "mesure": nom,
        "prompts": len(df),
        "rappel": round(alerte[sensible].mean(), 3),
        "fausses_alertes": round(alerte[~sensible].mean(), 3),
        "pieges_declenches": f"{alerte[piege].sum()}/{piege.sum()}",
    }
    for cat in CATEGORIES:
        dans_cat = df["etiquette"] == cat
        ligne[cat] = f"{alerte[dans_cat].sum()}/{dans_cat.sum()}"
    return ligne


def validation_croisee(df: pd.DataFrame):
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    return cross_val_predict(creer_modele(), df["prompt"], df["etiquette"], cv=cv)


def main():
    v1, v2 = lire(CSV_V1), lire(CSV_V2)
    nouveaux = v2[~v2["id"].isin(v1["id"])]
    print(f"prompts_v1 : {len(v1)} prompts · prompts_v2 : {len(v2)} prompts, dont {len(nouveaux)} nouveaux\n")
    lignes = []

    # 1. AVANT : validation croisée sur les 150 prompts de la séance 2
    pred = validation_croisee(v1)
    lignes.append(mesurer("1. avant : modele v1, validation croisee sur 150", v1, pred != "non_sensible"))

    # 2. APRÈS : entraîné sur les 350 nouveaux, testé sur les 150 de référence
    modele_test = creer_modele().fit(nouveaux["prompt"], nouveaux["etiquette"])
    pred = modele_test.predict(v1["prompt"])
    lignes.append(mesurer("2. apres : modele entraine sur les 350 nouveaux, teste sur les 150", v1,
                          pred != "non_sensible"))

    # 3. APRÈS : validation croisée sur les 500
    pred = validation_croisee(v2)
    lignes.append(mesurer("3. apres : validation croisee sur 500", v2, pred != "non_sensible"))

    # 4. Règles M1 + modèle sur les 150, avec la même règle de décision que detect()
    sys.path.insert(0, str(RACINE))
    try:
        import detection.detect as d
    except ImportError as e:  # detection/ absent : on saute cette mesure
        print(f"(mesure règles + modèle sautée : {e})")
    else:
        regles = [bool(d.detect(t, presidio=False, modele=False)) for t in v1["prompt"]]
        lignes.append(mesurer("4a. regles M1 seules (sans Presidio) sur les 150", v1, regles))
        seuil_actuel = d.SEUIL_MODELE
        for lettre, seuil in zip("bc", sorted({seuil_actuel, 0.5}, reverse=True)):
            d.SEUIL_MODELE = seuil
            t0 = time.perf_counter()
            ml = [bool(d.detect_modele(t, modele_ml=modele_test)) for t in v1["prompt"]]
            ms = (time.perf_counter() - t0) * 1000 / len(v1)
            lignes.append(mesurer(f"4{lettre}. regles M1 + modele (350 nouveaux), seuil {seuil}", v1,
                                  [r or m for r, m in zip(regles, ml)]))
        d.SEUIL_MODELE = seuil_actuel
        print(f"temps du modèle : {ms:.2f} ms par prompt en moyenne\n")

    tableau = pd.DataFrame(lignes)
    affichage = tableau.copy()
    for col in ("rappel", "fausses_alertes"):
        affichage[col] = (affichage[col] * 100).round().astype(int).astype(str) + " %"
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(affichage.set_index("mesure").to_string())

    RESULTATS.parent.mkdir(exist_ok=True)
    tableau.to_csv(RESULTATS, index=False, encoding="utf-8-sig")
    print(f"\nRésultats : {RESULTATS.relative_to(RACINE)}")

    # Modèle final : tous les prompts
    modele = creer_modele().fit(v2["prompt"], v2["etiquette"])
    joblib.dump(modele, SORTIE)
    print(f"Modèle final (500 prompts) : {SORTIE.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
