"""
Tests du renvoi à l'API des événements restés dans logs/evenements.jsonl (carte S3·32, #124),
avec une fausse API locale qui se comporte comme backend/src/app.js :
1 à 50 événements par envoi, 409 pour TOUT le paquet si un id existe déjà.

Lancer depuis la racine du dépôt (Python avec mitmproxy installé) :
    python proxy/test_renvoi.py

Les fichiers logs/ de ce test sont écrits dans un dossier temporaire.
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import types
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mitmproxy.test import taddons, tflow, tutils

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cybersentinel as cs  # noqa: E402

IBAN = "FR78 1009 6180 0409 4909 3295 718"  # fictif

# --- logs/ dans un dossier temporaire ---
DOSSIER = Path(tempfile.mkdtemp())
cs.FICHIER_EVENEMENTS = DOSSIER / "evenements.jsonl"
cs.FICHIER_ENVOYES = DOSSIER / "envoyes.txt"
cs.FICHIER_REFUSES = DOSSIER / "refuses.txt"

# --- les envois « en fil à part » sont faits tout de suite, pour pouvoir vérifier ---
cs.threading = types.SimpleNamespace(
    Thread=lambda target, args=(), daemon=None: types.SimpleNamespace(start=lambda: target(*args)),
)


# --- fausse API ---
class FausseAPI(BaseHTTPRequestHandler):
    base: dict[str, dict] = {}
    appels: list[int] = []  # taille de chaque paquet reçu

    def do_POST(self):
        paquet = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FausseAPI.appels.append(len(paquet))
        if not 1 <= len(paquet) <= 50:
            return self._repondre(400, {"erreur": "Envoyer entre 1 et 50 événements"})
        if any(e.get("action") not in ("bloquer", "masquer", "alerter", "laisser") for e in paquet):
            return self._repondre(400, {"erreur": "action invalide"})
        if any(e["id"] in FausseAPI.base for e in paquet):
            return self._repondre(409, {"erreur": "Un événement avec cet id existe déjà"})
        for e in paquet:
            FausseAPI.base[e["id"]] = e
        self._repondre(201, {"enregistres": len(paquet)})

    def _repondre(self, code, corps):
        donnees = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(donnees)))
        self.end_headers()
        self.wfile.write(donnees)

    def log_message(self, *args):
        pass


serveur = ThreadingHTTPServer(("127.0.0.1", 0), FausseAPI)
API = f"http://127.0.0.1:{serveur.server_address[1]}"
API_ETEINTE = "http://127.0.0.1:9"  # port fermé


def prompt_chatgpt(texte: str):
    corps = urllib.parse.urlencode({"prompt": texte}).encode()
    flow = tflow.tflow()
    flow.request = tutils.treq(
        method=b"POST", host="chatgpt.com", port=443, scheme=b"https", authority=b"chatgpt.com",
        path=b"/unauth-mweb/conversation/updates",
        headers=((b"content-type", b"application/x-www-form-urlencoded"),), content=corps,
    )
    return flow


echecs = 0


def verifier(nom: str, condition: bool, details: str = "") -> None:
    global echecs
    print(("OK     " if condition else "ÉCHEC  ") + nom + ("" if condition else f"\n       {details}"))
    echecs += not condition


def redemarrer_proxy():
    """Comme un redémarrage de mitmweb : la mémoire est vidée, seuls les fichiers restent."""
    cs._deja_traites = None


with taddons.context(cs) as tctx:
    # 1. API éteinte : 3 prompts, les événements restent dans le fichier
    tctx.configure(tctx.options, cs_api=API_ETEINTE)
    for n in range(3):
        cs.request(prompt_chatgpt(f"Prompt {n} : l'IBAN est {IBAN}"))
    verifier("API éteinte : 3 événements gardés dans le fichier", len(cs.en_attente()) == 3, str(cs.en_attente()))

    # 2. on rallume l'API et on redémarre le proxy : rattrapage au démarrage
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    tctx.configure(tctx.options, cs_api=API)
    redemarrer_proxy()
    cs.running()
    verifier("API rallumée : les 3 alertes arrivent", len(FausseAPI.base) == 3, str(len(FausseAPI.base)))
    verifier("plus rien en attente", cs.en_attente() == [])

    # 3. nouveau prompt + redémarrage : aucun doublon
    FausseAPI.appels.clear()
    cs.request(prompt_chatgpt(f"Encore {IBAN}"))
    redemarrer_proxy()
    cs.running()
    verifier("nouveau prompt : 1 seul envoi, pas de renvoi des anciens", FausseAPI.appels == [1], str(FausseAPI.appels))
    verifier("4 alertes en base, une fois chacune", len(FausseAPI.base) == 4)

    # 4. envoyes.txt perdu (ou événements envoyés avant cette version) : 409, puis un par un
    cs.FICHIER_ENVOYES.unlink()
    redemarrer_proxy()
    FausseAPI.appels.clear()
    cs.running()
    verifier("envoyes.txt perdu : 409 géré, toujours 4 alertes", len(FausseAPI.base) == 4 and cs.en_attente() == [],
             str(FausseAPI.appels))

    # 5. un événement invalide dans le fichier ne bloque pas les autres
    with open(cs.FICHIER_EVENEMENTS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": "abime-1", "action": "inconnue"}) + "\n")
        f.write("{ligne coupée\n")
    cs.request(prompt_chatgpt(f"Dernier {IBAN}"))
    verifier("événement invalide écarté (refuses.txt), le bon passe",
             len(FausseAPI.base) == 5 and "abime-1" in cs._lire_ids(cs.FICHIER_REFUSES) and cs.en_attente() == [])

    # 6. 60 événements en attente : 50 + 10
    tctx.configure(tctx.options, cs_api=API_ETEINTE)
    cs.request(prompt_chatgpt(" ".join(f"contact{n}@exemple-client.fr" for n in range(60))))
    tctx.configure(tctx.options, cs_api=API)
    FausseAPI.appels.clear()
    cs.running()
    verifier("60 événements : paquets de 50 + 10", FausseAPI.appels == [50, 10] and len(FausseAPI.base) == 65,
             f"{FausseAPI.appels} {len(FausseAPI.base)}")

serveur.shutdown()
print(f"\n{echecs} échec(s)")
sys.exit(1 if echecs else 0)
