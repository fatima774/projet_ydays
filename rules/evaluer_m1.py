"""
CyberSentinel · évaluation des règles M1 sur un jeu de prompts étiqueté.

Passe chaque prompt dans detect() (règles seules, sans le modèle) et compare
à la colonne « sensible » du CSV. Affiche, par étiquette :
  - les ratés       : prompt sensible où aucune règle ne déclenche ;
  - les fausses alertes : prompt non sensible où une règle déclenche.

Utilisation (depuis la racine du dépôt) :
    python rules/evaluer_m1.py                       # data/prompts_v1.csv
    python rules/evaluer_m1.py data/prompts_v2.csv   # un autre jeu

Résultats commentés : docs/erreurs-m1.md
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m1_detect import detect  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
CSV_DEFAUT = RACINE / "data" / "prompts_v1.csv"


def evaluer(chemin: Path) -> int:
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f))

    rates = defaultdict(list)
    fausses = defaultdict(list)
    total = defaultdict(int)
    trouves = defaultdict(int)
    for ligne in lignes:
        etiquette = ligne["etiquette"]
        sensible = ligne["sensible"] == "1"
        resultats = detect(ligne["prompt"])
        total[etiquette] += 1
        if sensible and resultats:
            trouves[etiquette] += 1
        elif sensible:
            rates[etiquette].append(ligne)
        elif resultats:
            fausses[etiquette].append((ligne, resultats))

    nb_sensibles = sum(v for k, v in total.items() if k != "non_sensible")
    nb_non = total.get("non_sensible", 0)
    nb_fausses = sum(len(v) for v in fausses.values())
    print(f"Jeu : {chemin.name} ({len(lignes)} prompts)")
    print(f"Rappel           : {sum(trouves.values())}/{nb_sensibles}")
    print(f"Fausses alertes  : {nb_fausses}/{nb_non}\n")

    print("Par étiquette (prompts sensibles trouvés) :")
    for etiquette in sorted(total):
        if etiquette != "non_sensible":
            print(f"  {etiquette:<18} {trouves[etiquette]}/{total[etiquette]}")

    print("\n=== Ratés (sensible, aucune règle ne déclenche)")
    for etiquette in sorted(rates):
        print(f"\n[{etiquette}] {len(rates[etiquette])} raté(s)")
        for ligne in rates[etiquette]:
            print(f"  {ligne['id']} : {ligne['prompt'][:140]}")

    print("\n=== Fausses alertes (non sensible, une règle déclenche)")
    if not nb_fausses:
        print("  aucune")
    for etiquette, liste in sorted(fausses.items()):
        for ligne, resultats in liste:
            regles = ", ".join(f"{r['regle']} ({r['extrait_masque']})" for r in resultats)
            print(f"  {ligne['id']} -> {regles} : {ligne['prompt'][:100]}")
    return 0


if __name__ == "__main__":
    sys.exit(evaluer(Path(sys.argv[1]) if len(sys.argv) > 1 else CSV_DEFAUT))
