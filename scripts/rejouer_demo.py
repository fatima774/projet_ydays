"""
CyberSentinel · rejeu de la démo sans le proxy (carte S3 · 34, #108).

Lit les prompts de démo (data/demo_prompts.csv : une PME fictive, « Atelier
Garonne », 30 prompts envoyés par la compta, les RH, l'informatique, les
commerciaux, la direction et le support), passe chacun dans detect(), construit
les événements au format de docs/format-evenement.md et les envoie à POST /events.

Sert à remplir le tableau de bord sans navigateur ni certificat, pour tester les
écrans (liste, détail, statistiques) et pour répéter la démo finale.

Utilisation, depuis la racine du dépôt (l'API doit tourner : docker compose up) :

    python scripts/rejouer_demo.py                        # envoie les 30 prompts
    python scripts/rejouer_demo.py --essai                # affiche, n'envoie rien
    python scripts/rejouer_demo.py --etaler 7             # dates réparties sur 7 jours
    python scripts/rejouer_demo.py --api http://192.168.1.20:3000
    python scripts/rejouer_demo.py --sans-presidio        # règles seules (rapide)

Dépendances : pyyaml (et Presidio si on veut les noms de personnes).
Le script n'utilise que la bibliothèque standard pour parler à l'API.

RGPD : comme le proxy, il n'envoie jamais la donnée en clair, seulement un
extrait de 200 caractères au plus où toutes les données sont masquées.
Toutes les données du fichier de démo sont INVENTÉES (clés de contrôle valides).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from detection import detect as module_detect  # noqa: E402
from detection.detect import VERSION, action_finale, detect, mask_text  # noqa: E402

FICHIER_DEMO = RACINE / "data" / "demo_prompts.csv"
TAILLE_PAQUET = 50          # l'API accepte 50 événements maximum par appel
ORDRE_ACTION = {"bloquer": 3, "masquer": 2, "alerter": 1}


# ---------------------------------------------------------------- événement

def extrait_autour(texte_masque: str, debut: int, fin: int, largeur: int = 200) -> str:
    """Contexte d'au plus `largeur` caractères autour de la donnée (même règle que le proxy)."""
    marge = max(0, (largeur - (fin - debut)) // 2)
    a, b = max(0, debut - marge), min(len(texte_masque), fin + marge)
    extrait = texte_masque[a:b][:largeur - 2]
    return ("…" if a > 0 else "") + extrait + ("…" if b < len(texte_masque) else "")


def nom_regle(f: dict) -> str:
    """Champ `regle` de l'événement : m1.iban, presidio.personne, modele."""
    if f["source"] == "regle":
        return f"m1.{f['regle']}"
    if f["source"] == "presidio":
        return f["regle"]            # déjà préfixé : presidio.personne, presidio.iban…
    return "modele"


def construire_evenements(ligne: dict, trouves: list[dict], date: datetime, latence_ms: int) -> list[dict]:
    """Un événement par donnée trouvée, tous avec le même requete_id (format-evenement.md § 5).

    L'action est celle que le proxy appliquerait en mode « démo » : bloquer si une
    donnée bloque la requête (alors tout est bloqué), sinon l'action de chaque donnée.
    """
    texte = ligne["prompt"]
    # RGPD : on masque toutes les zones précises AVANT de prendre un extrait
    masque = mask_text(texte, trouves)
    requete_id = str(uuid.uuid4())
    bloque = action_finale(trouves) == "bloquer"
    site = ligne["site_ia"]

    evenements = []
    for f in trouves:
        zone_precise = f["source"] != "modele"
        evenements.append({
            "id": str(uuid.uuid4()),
            "requete_id": requete_id,
            "date": date.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "source": {"poste": ligne["poste"], "module": "M1"},
            "site_ia": site,
            "type_donnee": f["libelle"],
            "regle": nom_regle(f),
            "detecteur": "regle" if f["source"] == "regle" else "modele",
            "score": round(float(f["score"]), 2),
            "etiquette": f["categorie"],
            "explication": f"{f['libelle']} détecté dans le prompt envoyé à {site} "
                           f"(service {ligne['service']}, rejeu de démo).",
            "action": "bloquer" if bloque else f["action"],
            "extrait_masque": extrait_autour(masque, f["debut"], f["fin"]) if zone_precise else "",
            "version_modele": f"detect-v{VERSION}",
            "latence_ms": latence_ms,
        })
    return evenements


# ---------------------------------------------------------------- API

def poster(api: str, paquet: list[dict]) -> tuple[int, dict]:
    requete = urllib.request.Request(
        f"{api.rstrip('/')}/events",
        data=json.dumps(paquet, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requete, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except json.JSONDecodeError:
            return e.code, {}


def api_joignable(api: str) -> bool:
    try:
        with urllib.request.urlopen(f"{api.rstrip('/')}/health", timeout=5) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


# ---------------------------------------------------------------- programme

def lire_prompts(chemin: Path) -> list[dict]:
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def dates_de_demo(n: int, etaler_jours: int, graine: int) -> list[datetime]:
    """n dates croissantes : à la suite (2 s d'écart) ou réparties sur les N derniers jours ouvrés."""
    maintenant = datetime.now(timezone.utc).replace(microsecond=0)
    if etaler_jours <= 0:
        return [maintenant - timedelta(seconds=2 * (n - 1 - i)) for i in range(n)]
    rng = random.Random(graine)
    dates = []
    for _ in range(n):
        jour = maintenant - timedelta(days=rng.randint(0, etaler_jours - 1))
        heure = jour.replace(hour=rng.randint(7, 16), minute=rng.randint(0, 59), second=rng.randint(0, 59))
        if heure > maintenant:                 # pas de date dans le futur : on passe à la veille
            heure -= timedelta(days=1)
        dates.append(heure)
    return sorted(dates)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Envoie les prompts de démo à l'API CyberSentinel, sans le proxy.")
    p.add_argument("--api", default="http://localhost:3000", help="adresse de l'API (défaut : %(default)s)")
    p.add_argument("--fichier", type=Path, default=FICHIER_DEMO, help="CSV des prompts (défaut : data/demo_prompts.csv)")
    p.add_argument("--essai", action="store_true", help="n'envoie rien, affiche les événements")
    p.add_argument("--etaler", type=int, default=0, metavar="JOURS",
                   help="répartit les dates sur les N derniers jours (utile pour la page statistiques)")
    p.add_argument("--sans-presidio", action="store_true", help="règles seules, sans Presidio")
    p.add_argument("--graine", type=int, default=2026, help="graine du hasard pour --etaler")
    args = p.parse_args(argv)

    lignes = lire_prompts(args.fichier)
    if not args.essai and not api_joignable(args.api):
        print(f"API injoignable sur {args.api} (GET /health). Lancer : docker compose up")
        print("Ou relancer avec --essai pour voir les événements sans les envoyer.")
        return 2

    presidio = False if args.sans_presidio else None
    if presidio is None:
        module_detect.prechauffer()   # chargement de spaCy hors du temps mesuré
    moteurs = "règles" + (" + Presidio" if presidio is None and module_detect.presidio_actif() else "")
    print(f"detect v{VERSION} ({moteurs}) — {len(lignes)} prompts de {args.fichier.name}\n")

    dates = dates_de_demo(len(lignes), args.etaler, args.graine)
    tous, rates, sans_alerte = [], [], 0
    for ligne, date in zip(lignes, dates):
        t0 = time.perf_counter()
        trouves = detect(ligne["prompt"], presidio=presidio)
        latence_ms = round((time.perf_counter() - t0) * 1000)
        evenements = construire_evenements(ligne, trouves, date, latence_ms)
        tous += evenements

        attendu = [r for r in ligne.get("attendu", "").split("|") if r]
        trouves_regles = [f["regle"] for f in trouves if f["source"] == "regle"]
        manque = [r for r in attendu if r not in trouves_regles and r != "sante"]
        if "sante" in attendu and not any(f["categorie"] == "sante" for f in trouves):
            manque.append("sante")
        if manque:
            rates.append((ligne["n"], manque))
        if not evenements:
            sans_alerte += 1

        action = action_finale(trouves) or "rien"
        types = ", ".join(e["type_donnee"] for e in evenements) or "—"
        print(f"  {ligne['n']:>2}. {ligne['site_ia']:<22} {action:<8} {types}")

    print(f"\n{len(tous)} événement(s) pour {len(lignes) - sans_alerte} prompt(s) ; "
          f"{sans_alerte} prompt(s) sans donnée sensible (pas d'alerte, c'est voulu pour les pièges).")
    for n, manque in rates:
        print(f"  ⚠ prompt {n} : attendu mais pas trouvé → {', '.join(manque)}")

    if args.essai:
        print("\nMode --essai : rien n'est envoyé. Premier événement :")
        print(json.dumps(tous[0], ensure_ascii=False, indent=2) if tous else "(aucun)")
        return 0

    envoyes = 0
    for i in range(0, len(tous), TAILLE_PAQUET):
        paquet = tous[i:i + TAILLE_PAQUET]
        code, reponse = poster(args.api, paquet)
        if code != 201:
            print(f"\nÉchec de l'envoi ({code}) : {json.dumps(reponse, ensure_ascii=False)}")
            return 1
        envoyes += reponse.get("enregistres", len(paquet))

    par_action = Counter(e["action"] for e in tous)
    print(f"\n✅ {envoyes} événement(s) enregistré(s) dans l'API ({dict(par_action)}).")
    print("   Ouvrir le tableau de bord : http://localhost:5173")
    return 0


if __name__ == "__main__":
    sys.exit(main())
