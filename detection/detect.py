"""CyberSentinel — point d'entrée unique de la détection (carte #52, Arno + Nolan).

Le proxy n'appelle que detect(texte). Ce module :
  1. appelle les règles d'Aloïs (rules/m1_detect.py) ;
  2. appelle Presidio (data/scripts/presidio_detector.py, carte 27) : noms de personnes,
     et en double sécurité e-mail, téléphone, IBAN, NIR, SIRET ;
  3. appelle le modèle ML (Data/IA) si l'option est activée et qu'il est entraîné
     (data/modele_baseline.joblib) ;
  4. fusionne, ajoute le champ "source" et trie par position.

Le modèle est réglé par la variable d'environnement CYBERSENTINEL_MODELE (carte S3 · 24) :
  0 ou absente (défaut) : désactivé, règles + Presidio seulement
  1                     : activé (avertissement si data/modele_baseline.joblib est absent)
Pour un seul appel : detect(texte, modele=True) ou detect(texte, modele=False).

Presidio est réglé par la variable d'environnement CYBERSENTINEL_PRESIDIO :
  auto (défaut) : actif si presidio + spaCy fr_core_news_lg sont installés, sinon ignoré
  1             : actif (avertissement si non installé)
  0             : désactivé
Le premier appel charge spaCy (quelques secondes) : appeler prechauffer() au démarrage.

Contrat complet : docs/detect.md
Évaluation     : python detection/detect.py data/prompts_v1.csv [--modele]
"""
from __future__ import annotations

import os
import re
import sys
import warnings
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "rules"))

try:
    from m1_detect import detect as _detect_regles          # règles d'Aloïs
    from m1_detect import mask_text as _mask_text_regles
    from m1_detect import is_exception, load_rules, mask
    REGLES_DISPONIBLES = True
except ImportError:
    # rules/m1_detect.py pas encore dans le dépôt : on tourne sans les règles.
    warnings.warn("rules/m1_detect.py introuvable : detect() tourne sans les règles d'Aloïs")
    REGLES_DISPONIBLES = False

    def _detect_regles(texte: str) -> list[dict]:
        return []

    def _mask_text_regles(texte: str, findings: list[dict]) -> str:
        for f in sorted(findings, key=lambda f: f["debut"], reverse=True):
            texte = texte[:f["debut"]] + f.get("extrait_masque", "") + texte[f["fin"]:]
        return texte

    def load_rules():
        return ()

    def is_exception(valeur: str, regle: dict) -> bool:
        return False

    def mask(valeur: str, debut: int = 0, fin: int = 0) -> str:
        return "".join(c if c.isspace() else "*" for c in valeur)

__all__ = ["detect", "mask_text", "action_finale", "detect_modele", "detect_presidio",
           "presidio_actif", "modele_disponible", "prechauffer", "UTILISER_MODELE", "VERSION"]

VERSION = "1.2"


def _option_activee(valeur: str | None) -> bool:
    return (valeur or "").strip().lower() in ("1", "oui", "true", "on", "yes")


CHEMIN_MODELE = RACINE / "data" / "modele_baseline.joblib"
UTILISER_MODELE = _option_activee(os.environ.get("CYBERSENTINEL_MODELE"))  # défaut : sans le modèle
SEUIL_MODELE = float(os.environ.get("CYBERSENTINEL_SEUIL_MODELE", "0.6"))  # en dessous, le modèle ne signale rien
ACTION_MODELE = "alerter"   # le modèle n'est jamais "masquer" (il vise tout le texte)

ORDRE_ACTION = {"bloquer": 3, "masquer": 2, "alerter": 1}

PRIORITE_PAR_CATEGORIE = {   # à valider avec Aloïs
    "sante": "critique",
    "secret_technique": "critique",
    "finance": "haute",
    "identite": "haute",
    "donnees_clients": "moyenne",
}

LIBELLE_PAR_CATEGORIE = {
    "sante": "Donnée de santé",
    "secret_technique": "Secret technique",
    "finance": "Donnée financière",
    "identite": "Donnée d'identité",
    "donnees_clients": "Données clients",
}


# ------------------------------------------------------------------ modèle ML

_modele = None
_modele_charge = False


def _charger_modele():
    """Charge le modèle une seule fois. Absent ou illisible → None (règles seules)."""
    global _modele, _modele_charge
    if not _modele_charge:
        _modele_charge = True
        try:
            import joblib
            _modele = joblib.load(CHEMIN_MODELE)
        except Exception as e:
            _modele = None
            warnings.warn(f"modèle ML non chargé ({CHEMIN_MODELE.name} : {e.__class__.__name__}) : "
                          "detect() continue sans lui. Lancer python data/baseline.py pour l'entraîner.")
    return _modele


def modele_disponible() -> bool:
    """True si data/modele_baseline.joblib existe et se charge."""
    return _charger_modele() is not None


def detect_modele(texte: str, modele_ml=None) -> list[dict]:
    """Détection sur tout le texte par le modèle. [] si pas de modèle ou rien de sûr.

    `modele_ml` : un modèle déjà chargé (sert aux mesures de data/baseline.py) ;
    par défaut, celui de data/modele_baseline.joblib.
    """
    modele = modele_ml if modele_ml is not None else _charger_modele()
    if modele is None:
        return []

    probas = modele.predict_proba([texte])[0]
    i = int(probas.argmax())
    categorie = str(modele.classes_[i])
    score = float(probas[i])

    if categorie == "non_sensible" or score < SEUIL_MODELE:
        return []

    return [{
        "regle": f"ml.{categorie}",
        "libelle": LIBELLE_PAR_CATEGORIE.get(categorie, categorie),
        "categorie": categorie,
        "priorite": PRIORITE_PAR_CATEGORIE.get(categorie, "moyenne"),
        "score": round(score, 2),
        "action": ACTION_MODELE,
        "motif": "modele",
        "debut": 0,
        "fin": len(texte),
        "extrait_masque": "",
        "source": "modele",
    }]


# ------------------------------------------------------------------ Presidio (étage 2)

# Entités Presidio gardées -> règle M1 dont on reprend libellé, catégorie, priorité,
# action, masquage et liste d'exceptions. None = nom de personne (pas de règle M1).
# LOCATION, ORGANIZATION, DATE_TIME, URL sont écartés : surtout des fausses alertes
# (« France », « TVA », « Dockerfile »), voir docs/choix-modele-metriques.md.
ENTITES_PRESIDIO = {
    "PERSON": None,
    "EMAIL_ADDRESS": "email",
    "PHONE_NUMBER": "telephone",
    "FR_PHONE": "telephone",
    "IBAN_CODE": "iban",
    "FR_IBAN": "iban",
    "FR_NIR": "nir",
    "FR_SIRET": "siret",
}

META_PERSONNE = {
    "libelle": "Nom de personne",
    "categorie": "identite",
    "priorite": "moyenne",
    "action": "alerter",   # un nom seul n'est pas bloquant : c'est le classifieur qui juge le contexte
    "masquage": {"debut": 1, "fin": 0},
}

SEUIL_PRESIDIO = 0.5
_NOM_SUSPECT = re.compile(r"[\d_@/\\=<>{}()\[\]]")   # « API_KEY », empreintes SHA-256, code…

_presidio = None
_presidio_charge = False


def _mode_presidio() -> str:
    return os.environ.get("CYBERSENTINEL_PRESIDIO", "auto").strip().lower()


def _charger_presidio():
    """Charge Presidio + spaCy une seule fois. Absent ou désactivé → None."""
    global _presidio, _presidio_charge
    if not _presidio_charge:
        _presidio_charge = True
        if _mode_presidio() in ("0", "non", "false", "off"):
            return None
        try:
            sys.path.insert(0, str(RACINE / "data" / "scripts"))
            from presidio_detector import creer_analyzer
            _presidio = creer_analyzer()
        except Exception as e:  # presidio, spaCy ou le modèle fr_core_news_lg absent
            _presidio = None
            if _mode_presidio() in ("1", "oui", "true", "on"):
                warnings.warn(f"Presidio demandé mais indisponible, detect() tourne sans : {e}")
    return _presidio


def presidio_actif() -> bool:
    return _charger_presidio() is not None


def prechauffer() -> None:
    """À appeler au démarrage du proxy : charge spaCy et le modèle pour que le 1er prompt soit rapide."""
    if _charger_presidio() is not None:
        _presidio.analyze(text="Échauffement de Presidio.", language="fr")
    if UTILISER_MODELE:
        _charger_modele()


def _meta_regle(regle_id: str) -> dict | None:
    for r in load_rules():
        if r["id"] == regle_id:
            return r
    return None


def detect_presidio(texte: str, deja_trouves: list[dict] = ()) -> list[dict]:
    """Détections Presidio qui ne recouvrent aucune zone de `deja_trouves`. [] si Presidio inactif."""
    analyzer = _charger_presidio()
    if analyzer is None:
        return []

    resultats = analyzer.analyze(text=texte, language="fr", entities=list(ENTITES_PRESIDIO),
                                 score_threshold=SEUIL_PRESIDIO)
    # Le plus sûr et le plus long d'abord : FR_IBAN (1.0) passe avant IBAN_CODE sur la même zone.
    resultats.sort(key=lambda r: (-r.score, -(r.end - r.start)))

    zones = [(f["debut"], f["fin"]) for f in deja_trouves if f.get("motif") != "modele"]
    trouves = []
    for r in resultats:
        if any(r.start < fin and debut < r.end for debut, fin in zones):
            continue
        valeur = texte[r.start:r.end]
        regle_id = ENTITES_PRESIDIO[r.entity_type]

        if regle_id is None:
            # Un nom commence par une majuscule (« hasher » n'en est pas un) et n'est pas
            # tout en capitales (« HT », « MFA ») ni du code (« API_KEY »).
            if (_NOM_SUSPECT.search(valeur) or not valeur[:1].isupper()
                    or not any(c.islower() for c in valeur)):
                continue
            meta, regle = META_PERSONNE, "presidio.personne"
        else:
            meta = _meta_regle(regle_id) or {"libelle": regle_id, "categorie": "identite",
                                              "priorite": "moyenne", "action": "alerter"}
            if is_exception(valeur, meta):   # même liste blanche que les règles (IBAN de doc…)
                continue
            regle = f"presidio.{regle_id}"

        masquage = meta.get("masquage", {})
        zones.append((r.start, r.end))
        trouves.append({
            "regle": regle,
            "libelle": meta["libelle"],
            "categorie": meta["categorie"],
            "priorite": meta["priorite"],
            "score": round(float(r.score), 2),
            "action": meta["action"],
            "motif": r.entity_type,
            "debut": r.start,
            "fin": r.end,
            "extrait_masque": mask(valeur, masquage.get("debut", 0), masquage.get("fin", 0)),
            "source": "presidio",
        })
    return trouves


# ------------------------------------------------------------------ API publique

def detect(texte: str, presidio: bool | None = None, modele: bool | None = None) -> list[dict]:
    """Renvoie les données sensibles trouvées dans `texte` (règles + Presidio + modèle), triées par position.

    presidio : None = selon CYBERSENTINEL_PRESIDIO ; False = sans Presidio (mesures de comparaison).
    modele   : None = selon CYBERSENTINEL_MODELE (désactivé par défaut) ; True = avec ; False = sans.
               Sans fichier modèle, detect() tourne sans lui, même avec modele=True.
    """
    if not isinstance(texte, str) or not texte.strip():
        return []

    resultats = [{**f, "source": "regle"} for f in _detect_regles(texte)]

    # Presidio n'ajoute que des zones que les règles n'ont pas déjà prises.
    if presidio is not False:
        resultats += detect_presidio(texte, resultats)

    # Le modèle n'ajoute une alerte que si règles et Presidio n'ont rien trouvé dans cette catégorie.
    if UTILISER_MODELE if modele is None else modele:
        categories_regles = {f.get("categorie") for f in resultats}
        for f in detect_modele(texte):
            if f["categorie"] not in categories_regles:
                resultats.append(f)

    return sorted(resultats, key=lambda f: (f["debut"], f["fin"]))


def mask_text(texte: str, findings: list[dict]) -> str:
    """Masque les zones trouvées par les règles et Presidio. Les détections du modèle (tout le texte) sont ignorées."""
    zones = [f for f in findings if f.get("motif") != "modele" and f.get("source") != "modele"]
    return _mask_text_regles(texte, zones)


def action_finale(findings: list[dict]) -> str | None:
    """Action la plus forte : bloquer > masquer > alerter. None si rien trouvé."""
    actions = [f["action"] for f in findings if f.get("action") in ORDRE_ACTION]
    return max(actions, key=ORDRE_ACTION.__getitem__) if actions else None


# ------------------------------------------------------------------ évaluation

if __name__ == "__main__":
    import argparse
    import csv
    import time
    from collections import Counter, defaultdict

    parser = argparse.ArgumentParser(description="Évalue detect() sur un jeu de prompts étiquetés.")
    parser.add_argument("csv", nargs="?", default=str(RACINE / "data" / "prompts_v1.csv"))
    choix = parser.add_mutually_exclusive_group()
    choix.add_argument("--modele", dest="modele", action="store_true", default=None, help="avec le modèle ML")
    choix.add_argument("--sans-modele", dest="modele", action="store_false", help="sans le modèle ML")
    args = parser.parse_args()
    avec_modele = UTILISER_MODELE if args.modele is None else args.modele

    with open(args.csv, encoding="utf-8-sig") as f:
        lignes = list(csv.DictReader(f))

    prechauffer()  # le chargement de spaCy n'entre pas dans le temps mesuré
    if avec_modele:
        _charger_modele()
    t0 = time.perf_counter()
    resultats = [detect(l["prompt"], modele=avec_modele) for l in lignes]
    ms = (time.perf_counter() - t0) * 1000 / len(lignes)

    par_cat = defaultdict(lambda: [0, 0])
    sources = Counter()
    for l, r in zip(lignes, resultats):
        par_cat[l["etiquette"]][0] += bool(r)
        par_cat[l["etiquette"]][1] += 1
        if r and l["sensible"] == "1":
            sources["+".join(sorted({f["source"] for f in r}))] += 1

    sens = [bool(r) for l, r in zip(lignes, resultats) if l["sensible"] == "1"]
    nons = [bool(r) for l, r in zip(lignes, resultats) if l["sensible"] == "0"]
    pieg = [bool(r) for l, r in zip(lignes, resultats) if l["piege"] == "1"]

    print(f"detect v{VERSION} — règles {'OK' if REGLES_DISPONIBLES else 'ABSENTES'}, "
          f"Presidio {'actif' if presidio_actif() else 'inactif'}, "
          f"modèle {('activé, seuil %.2f' % SEUIL_MODELE) if avec_modele and modele_disponible() else 'activé mais absent' if avec_modele else 'désactivé'}")
    print(f"  rappel          : {sum(sens)}/{len(sens)} = {sum(sens) / len(sens):.0%}")
    print(f"  fausses alertes : {sum(nons)}/{len(nons)} = {sum(nons) / len(nons):.0%}  (pièges : {sum(pieg)}/{len(pieg)})")
    print(f"  temps moyen     : {ms:.2f} ms/prompt")
    print(f"  sensibles trouvés par : {dict(sources)}")
    for cat, (ok, n) in sorted(par_cat.items()):
        print(f"  {cat:<17} {ok}/{n}")
    if avec_modele and modele_disponible():
        print("  ⚠ le modèle final est entraîné sur data/prompts_v2.csv, qui contient les 150 prompts de v1 : "
              "scores optimistes. Mesure honnête : python data/baseline.py")
