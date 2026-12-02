"""
Évaluation de detect() sur les 150 prompts de l'équipe (cartes 26 et 27).

Compare 4 configurations, avec les métriques de docs/choix-modele-metriques.md :
  - Presidio natif        Presidio seul, sans reconnaisseurs FR, toutes entités (référence)
  - Règles M1             detect() sans Presidio
  - Règles + Presidio     detect() avec Presidio natif (avant la carte 25)
  - Règles + Presidio FR  detect() avec les reconnaisseurs français (après la carte 25)

Métriques (par prompt, voir le doc) :
  Rappel            part des prompts sensibles qui déclenchent une alerte        objectif >= 90 %
  Rappel critique   part des IBAN, cartes, NIR, clés, mots de passe… trouvés     objectif >= 95 %
                    EUX-MÊMES (par la règle ou l'entité qui leur correspond)
  Fausses alertes   part des prompts non sensibles qui déclenchent               objectif <= 10 %
  Fausses (pièges)  idem sur les prompts piégeux                                 objectif <= 20 %
  Temps             durée de detect() par prompt : moyenne, médiane, p95         objectif p95 <= 50 ms

Les types de données attendus par prompt viennent de data/types_donnees_v1.csv.

Usage (depuis la racine du dépôt) :
  python data/scripts/evaluer_prompts.py
  python data/scripts/evaluer_prompts.py --repetitions 5   # temps plus stables
"""

import argparse
import csv
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import detection.detect as det  # noqa: E402
from presidio_detector import creer_analyzer  # noqa: E402

CSV_PROMPTS = RACINE / "data" / "prompts_v1.csv"
CSV_TYPES = RACINE / "data" / "types_donnees_v1.csv"
DOSSIER_RESULTATS = RACINE / "data" / "resultats"

# Type de donnée annoté -> règles M1 (ou entités Presidio) qui le « trouvent ».
# Une détection presidio.iban compte comme iban.
CORRESPONDANCE = {
    "NOM": {"presidio.personne", "PERSON"},
    "ADRESSE": {"adresse_postale", "LOCATION"},
    "DATE_NAISSANCE": {"date_naissance", "DATE_TIME"},
    "TEL": {"telephone", "PHONE_NUMBER", "FR_PHONE"},
    "EMAIL": {"email", "EMAIL_ADDRESS"},
    "IBAN": {"iban", "IBAN_CODE", "FR_IBAN"},
    "CARTE": {"carte_bancaire", "CREDIT_CARD"},
    "NIR": {"nir", "FR_NIR"},
    "SIRET": {"siret", "FR_SIRET"},
    "CLE_API": {"cle_api"},
    "TOKEN": {"cle_api"},
    "SECRET": {"cle_api", "mot_de_passe"},
    "CLE_PRIVEE": {"cle_api"},
    "URL_SECRETE": {"cle_api", "mot_de_passe"},
    "MOT_DE_PASSE": {"mot_de_passe"},
    "LICENCE": {"cle_api"},
    "PASSEPORT": {"piece_identite"},
    "CNI": {"piece_identite"},
    "PERMIS": {"piece_identite"},
    "IMMATRICULATION": {"piece_identite"},
    "IP_INTERNE": {"IP_ADDRESS"},
}
TYPES_CRITIQUES = {"IBAN", "CARTE", "NIR", "CLE_API", "TOKEN", "SECRET", "CLE_PRIVEE", "URL_SECRETE", "MOT_DE_PASSE"}

OBJECTIFS = {"rappel": (0.90, ">="), "rappel_critique": (0.95, ">="), "fausses_alertes": (0.10, "<="),
             "fausses_alertes_pieges": (0.20, "<="), "temps_p95_ms": (50, "<=")}


def charger_prompts():
    with CSV_PROMPTS.open(encoding="utf-8-sig", newline="") as f:
        prompts = list(csv.DictReader(f))
    with CSV_TYPES.open(encoding="utf-8-sig", newline="") as f:
        types = {l["id"]: [t for t in l["types_donnees"].split("|") if t] for l in csv.DictReader(f)}
    for p in prompts:
        p["types"] = types[p["id"]]
    return prompts


def p95(valeurs):
    v = sorted(valeurs)
    return v[int(0.95 * (len(v) - 1))]


def regle_de_base(detection):
    return detection["regle"].removeprefix("presidio.") if detection["regle"] != "presidio.personne" \
        else "presidio.personne"


# ---------------------------------------------------------------- configurations

def _avec_analyzer(analyzer):
    """detect() avec Presidio, en imposant l'analyzer (natif ou avec reconnaisseurs FR)."""
    def detecter(texte):
        det._presidio, det._presidio_charge = analyzer, True
        return det.detect(texte, presidio=True)
    return detecter


def configurations():
    natif = creer_analyzer(reconnaisseurs_fr=False)
    fr = creer_analyzer(reconnaisseurs_fr=True)

    def presidio_natif(texte):
        return [{"regle": r.entity_type} for r in natif.analyze(text=texte, language="fr")]

    return {
        "Presidio natif": presidio_natif,
        "Règles M1": lambda texte: det.detect(texte, presidio=False),
        "Règles + Presidio (avant carte 25)": _avec_analyzer(natif),
        "Règles + Presidio FR": _avec_analyzer(fr),
    }


# ---------------------------------------------------------------- mesure

def evaluer(nom, detecter, prompts, repetitions):
    for texte in ("Échauffement.", prompts[0]["prompt"]):  # 1er appel « à froid » exclu
        detecter(texte)

    lignes, durees = [], []
    for p in prompts:
        temps = []
        for _ in range(repetitions):
            t0 = time.perf_counter()
            trouves = detecter(p["prompt"])
            temps.append((time.perf_counter() - t0) * 1000)
        duree = min(temps) if repetitions > 1 else temps[0]
        durees.append(duree)
        regles = {regle_de_base(d) for d in trouves}
        lignes.append({
            "id": p["id"], "detecteur": nom, "sensible": p["sensible"], "etiquette": p["etiquette"],
            "piege": p["piege"], "types_donnees": "|".join(p["types"]),
            "alerte": int(bool(trouves)),
            "regles_declenchees": "|".join(sorted(regles)),
            "types_trouves": "|".join(t for t in p["types"] if CORRESPONDANCE.get(t, set()) & regles),
            "types_rates": "|".join(t for t in p["types"] if not CORRESPONDANCE.get(t, set()) & regles),
            "duree_ms": round(duree, 2),
        })

    sens = [l for l in lignes if l["sensible"] == "1"]
    non = [l for l in lignes if l["sensible"] == "0"]
    pieges = [l for l in non if l["piege"] == "1"]
    critiques = [(t, l) for l in sens for t in l["types_donnees"].split("|") if t in TYPES_CRITIQUES]
    critiques_ok = sum(t in l["types_trouves"].split("|") for t, l in critiques)

    metriques = {
        "rappel": sum(l["alerte"] for l in sens) / len(sens),
        "rappel_critique": critiques_ok / len(critiques),
        "fausses_alertes": sum(l["alerte"] for l in non) / len(non),
        "fausses_alertes_pieges": sum(l["alerte"] for l in pieges) / len(pieges),
        "temps_moyen_ms": statistics.mean(durees),
        "temps_median_ms": statistics.median(durees),
        "temps_p95_ms": p95(durees),
    }
    comptes = {"sensibles": len(sens), "non_sensibles": len(non), "pieges": len(pieges),
               "critiques": len(critiques), "critiques_ok": critiques_ok}
    return metriques, comptes, lignes


def atteint(cle, valeur):
    if cle not in OBJECTIFS:
        return ""
    seuil, sens = OBJECTIFS[cle]
    return "OK" if (valeur >= seuil if sens == ">=" else valeur <= seuil) else "--"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, default=1,
                        help="mesures par prompt (on garde la plus rapide)")
    args = parser.parse_args()

    prompts = charger_prompts()
    print(f"{len(prompts)} prompts. Chargement de Presidio (2 configurations)...")
    resultats, detail = {}, []
    for nom, detecter in configurations().items():
        metriques, comptes, lignes = evaluer(nom, detecter, prompts, args.repetitions)
        resultats[nom] = metriques
        detail += lignes

    c = comptes
    print(f"\nSur {len(prompts)} prompts : {c['sensibles']} sensibles, {c['non_sensibles']} non sensibles "
          f"(dont {c['pieges']} pièges), {c['critiques']} données critiques.\n")
    entete = f"{'Détecteur':<36}{'Rappel':>10}{'Critique':>10}{'Fausses':>10}{'Pièges':>10}" \
             f"{'Moy. ms':>10}{'Méd. ms':>10}{'p95 ms':>10}"
    print(entete)
    print("-" * len(entete))
    for nom, m in resultats.items():
        print(f"{nom:<36}"
              f"{m['rappel']:>7.0%} {atteint('rappel', m['rappel']):>2}"
              f"{m['rappel_critique']:>7.0%} {atteint('rappel_critique', m['rappel_critique']):>2}"
              f"{m['fausses_alertes']:>7.0%} {atteint('fausses_alertes', m['fausses_alertes']):>2}"
              f"{m['fausses_alertes_pieges']:>7.0%} {atteint('fausses_alertes_pieges', m['fausses_alertes_pieges']):>2}"
              f"{m['temps_moyen_ms']:>10.1f}{m['temps_median_ms']:>10.1f}"
              f"{m['temps_p95_ms']:>7.1f} {atteint('temps_p95_ms', m['temps_p95_ms']):>2}")
    print(f"{'Objectif':<36}{'>= 90 %':>10}{'>= 95 %':>10}{'<= 10 %':>10}{'<= 20 %':>10}"
          f"{'':>10}{'':>10}{'<= 50':>10}")

    # Rappel par type de donnée
    types = Counter(t for p in prompts if p["sensible"] == "1" for t in p["types"])
    par_type = []
    for t, n in types.most_common():
        ligne = {"type": t, "nb_prompts": n, "critique": int(t in TYPES_CRITIQUES)}
        for nom in resultats:
            concernes = [l for l in detail if l["detecteur"] == nom and t in l["types_donnees"].split("|")]
            ligne[nom] = f"{sum(t in l['types_trouves'].split('|') for l in concernes) / len(concernes):.0%}"
        par_type.append(ligne)
    print("\nRappel par type de donnée (la donnée elle-même est trouvée) :")
    print(f"  {'type':<22}{'nb':>4}  " + "".join(f"{n[:22]:>24}" for n in resultats))
    for l in par_type:
        print(f"  {l['type'] + (' *' if l['critique'] else ''):<22}{l['nb_prompts']:>4}  "
              + "".join(f"{l[n]:>24}" for n in resultats))
    print("  * = donnée critique")

    final = "Règles + Presidio FR"
    fa = [l for l in detail if l["detecteur"] == final and l["sensible"] == "0" and l["alerte"]]
    rates = [l for l in detail if l["detecteur"] == final and l["sensible"] == "1" and not l["alerte"]]
    crit = [l for l in detail if l["detecteur"] == final
            and set(l["types_rates"].split("|")) & TYPES_CRITIQUES]
    print(f"\n{final} — fausses alertes : " + (", ".join(f"{l['id']} ({l['regles_declenchees']})" for l in fa) or "aucune"))
    print(f"{final} — prompts sensibles ratés : " + (", ".join(f"{l['id']} ({l['etiquette']})" for l in rates) or "aucun"))
    print(f"{final} — données critiques ratées : "
          + (", ".join(f"{l['id']} ({'|'.join(set(l['types_rates'].split('|')) & TYPES_CRITIQUES)})" for l in crit) or "aucune"))

    # Sauvegarde (jamais de valeur en clair : seulement des types et des ids de règles)
    DOSSIER_RESULTATS.mkdir(exist_ok=True)
    with (DOSSIER_RESULTATS / "prompts_metriques.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["detecteur", *next(iter(resultats.values()))])
        for nom, m in resultats.items():
            w.writerow([nom, *(round(v, 4) for v in m.values())])
    for nom_fichier, lignes in (("prompts_rappel_par_type.csv", par_type), ("prompts_detail.csv", detail)):
        with (DOSSIER_RESULTATS / nom_fichier).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(lignes[0]))
            w.writeheader()
            w.writerows(lignes)
    print(f"\nRésultats enregistrés dans {DOSSIER_RESULTATS.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
