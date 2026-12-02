"""
CyberSentinel · Module 2 : détection des paquets inventés (PyPI).

Lit les règles de rules/m2.yaml et expose :

    signaux(snapshot, nom, top) -> list[str]     # ex. ["M2-03", "M2-04"]
    decision(signaux) -> str                      # "bloquer" | "alerter" | "laisser"
    interroger(nom) -> dict                       # relevé live sur pypi.org

Utilisation en ligne de commande :
    python rules/m2_check.py --test          # vérifie les exemples (hors ligne)
    python rules/m2_check.py requests        # interroge PyPI pour un nom

Le mode --test n'utilise pas le réseau : il relit le relevé (snapshot)
enregistré dans m2.yaml pour chaque exemple.

Limite : les téléchargements mensuels (M2-02) viennent de pypistats.org.
Si ce service ne répond pas, M2-02 n'est pas évalué (telechargements = None).
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent
CHEMIN_REGLES = RACINE / "m2.yaml"
CHEMIN_TOP = RACINE / "m2_top_paquets.txt"

SEUIL_RECENT_JOURS = 30
SEUIL_PEU_TELECHARGE = 1000
DISTANCE_MAX = 2


def normaliser(nom: str) -> str:
    """PyPI ignore la casse, les tirets, les points et les underscores."""
    return nom.strip().lower().replace("_", "-").replace(".", "-")


def distance_edition(a: str, b: str) -> int:
    """Distance de Levenshtein (insertions, suppressions, remplacements)."""
    if len(a) < len(b):
        a, b = b, a
    precedente = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        courante = [i]
        for j, cb in enumerate(b, start=1):
            cout = 0 if ca == cb else 1
            courante.append(min(
                courante[j - 1] + 1,       # insertion
                precedente[j] + 1,         # suppression
                precedente[j - 1] + cout,  # remplacement
            ))
        precedente = courante
    return precedente[-1]


def charger_top(chemin: Path = CHEMIN_TOP) -> list[str]:
    """Liste des paquets connus, un nom par ligne (les lignes « # » sont ignorées)."""
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    return [normaliser(l) for l in lignes if l.strip() and not l.startswith("#")]


def signaux(snapshot: dict, nom: str, top: list[str]) -> list[str]:
    """Renvoie les identifiants des règles M2 qui se déclenchent."""
    trouves = []

    age = snapshot.get("age_jours")
    if snapshot.get("existe") and age is not None and age < SEUIL_RECENT_JOURS:
        trouves.append("M2-01")

    telechargements = snapshot.get("telechargements_mois")
    if telechargements is not None and telechargements < SEUIL_PEU_TELECHARGE:
        trouves.append("M2-02")

    nom_n = normaliser(nom)
    if top:
        plus_proche = min(distance_edition(nom_n, t) for t in top)
        # distance 0 = nom connu lui-même, donc pas de signal
        if 0 < plus_proche <= DISTANCE_MAX:
            trouves.append("M2-03")

    if not snapshot.get("existe"):
        trouves.append("M2-04")

    return trouves


def decision(trouves: list[str]) -> str:
    """Bloquer si au moins deux signaux, alerter si un seul, sinon laisser passer."""
    if len(trouves) >= 2:
        return "bloquer"
    if len(trouves) == 1:
        return "alerter"
    return "laisser"


def interroger(nom: str) -> dict:
    """Relevé live sur pypi.org. Ne lève pas d'exception : l'erreur est dans le dict."""
    url = f"https://pypi.org/pypi/{normaliser(nom)}/json"
    try:
        with urllib.request.urlopen(url, timeout=15) as reponse:
            donnees = json.load(reponse)
    except urllib.error.HTTPError as erreur:
        if erreur.code == 404:
            return {"existe": False, "age_jours": None, "telechargements_mois": None}
        return {"erreur": f"PyPI a répondu {erreur.code}"}
    except (urllib.error.URLError, TimeoutError) as erreur:
        return {"erreur": f"PyPI injoignable : {erreur}"}

    dates = [
        fichier["upload_time_iso_8601"]
        for versions in donnees.get("releases", {}).values()
        for fichier in versions[:1]
    ]
    age = None
    if dates:
        premiere = datetime.fromisoformat(min(dates).replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - premiere).days

    return {"existe": True, "age_jours": age, "telechargements_mois": None}


def nom_des_regles() -> dict[str, str]:
    """Correspondance identifiant -> nom lisible (paquet_inexistant, etc.)."""
    donnees = yaml.safe_load(CHEMIN_REGLES.read_text(encoding="utf-8"))
    return {r["id"]: r["nom"] for r in donnees["regles"]}


def tester() -> int:
    """Vérifie chaque exemple de m2.yaml contre son relevé. Renvoie 0 si tout passe."""
    donnees = yaml.safe_load(CHEMIN_REGLES.read_text(encoding="utf-8"))
    top = charger_top()
    exemples = donnees["exemples"]
    total = ok = 0

    for cas in exemples["declenchent"]:
        total += 1
        obtenu = signaux(cas["snapshot"], cas["nom"], top)
        attendu = cas["signaux"]
        if sorted(obtenu) == sorted(attendu):
            ok += 1
        else:
            print(f"KO  {cas['nom']} : attendu {attendu}, obtenu {obtenu}")

    for cas in exemples["non_declenchent"]:
        total += 1
        obtenu = signaux(cas["snapshot"], cas["nom"], top)
        if not obtenu:
            ok += 1
        else:
            print(f"KO  {cas['nom']} : aucun signal attendu, obtenu {obtenu}")

    print(f"{ok}/{total} exemples OK")
    return 0 if ok == total else 1


def main(argv: list[str]) -> int:
    if argv == ["--test"]:
        return tester()
    if len(argv) != 1:
        print(__doc__)
        return 2

    nom = argv[0]
    releve = interroger(nom)
    if "erreur" in releve:
        print(f"{nom} : {releve['erreur']}")
        return 1

    trouves = signaux(releve, nom, charger_top())
    noms = nom_des_regles()
    print(f"{nom} : existe={releve['existe']} age_jours={releve['age_jours']}")
    print(f"signaux : {', '.join(f'{t} ({noms[t]})' for t in trouves) or 'aucun'}")
    print(f"décision : {decision(trouves)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
