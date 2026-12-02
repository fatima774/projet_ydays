"""
Tests du masquage avant envoi (carte S3·05, #79), sans navigateur ni Internet :
on fabrique des requêtes ChatGPT (format capturé le 12/11, voir
docs/captures-sites-ia.md) et on les passe dans l'addon.

Lancer depuis la racine du dépôt (Python avec mitmproxy installé :
pip install mitmproxy pyyaml) :
    python proxy/test_masquage.py

Toutes les données sont fictives (IBAN généré avec une clé valide).
"""
from __future__ import annotations

import json
import sys
import urllib.parse
from pathlib import Path

from mitmproxy.test import taddons, tflow, tutils

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cybersentinel as cs  # noqa: E402

IBAN = "FR78 1009 6180 0409 4909 3295 718"   # fictif, clé valide (FR76 3000 6000… est ignoré exprès)
EMAIL = "jean.dupont@exemple-client.fr"


def requete(chemin: str, corps: bytes, type_contenu: str, hote: str = "chatgpt.com"):
    flow = tflow.tflow()
    flow.request = tutils.treq(
        method=b"POST", host=hote, port=443, scheme=b"https", authority=hote.encode(),
        path=chemin.encode(), headers=((b"content-type", type_contenu.encode()),), content=corps,
    )
    flow.request.headers["content-length"] = str(len(corps))
    return flow


def formulaire_chatgpt(prompt: str):
    corps = urllib.parse.urlencode(
        {"prompt": prompt, "conversation_mode": "primary_assistant", "model": "auto"}
    ).encode()
    return requete("/unauth-mweb/conversation/updates", corps, "application/x-www-form-urlencoded")


CONTEXTE = taddons.context(cs)  # appelle load() : options cs_bloquer, cs_api, cs_masquer
TCTX = CONTEXTE.__enter__()
EVENEMENTS: list[dict] = []  # événements de la dernière requête (au lieu de logs/evenements.jsonl)
cs.ecrire = lambda evenements: EVENEMENTS.extend(evenements)


def passer(flow, cs_bloquer=False, cs_masquer=True):
    # cs_api vide : pas d'envoi à l'API pendant les tests
    TCTX.configure(TCTX.options, cs_api="", cs_bloquer=cs_bloquer, cs_masquer=cs_masquer)
    EVENEMENTS.clear()
    cs.request(flow)
    return flow


def actions() -> list[str]:
    return [e["action"] for e in EVENEMENTS]


echecs = 0


def verifier(nom: str, condition: bool, details: str = "") -> None:
    global echecs
    print(("OK     " if condition else "ÉCHEC  ") + nom + ("" if condition else f"\n       {details}"))
    echecs += not condition


# 1. IBAN (action bloquer, blocage désactivé) : remplacé par [IBAN], la requête part
f = passer(formulaire_chatgpt(f"Rédige un mail au client avec notre IBAN {IBAN} stp"))
corps = f.request.get_text()
verifier("ChatGPT : l'IBAN ne part plus", IBAN not in corps and "1009" not in corps, corps)
verifier("ChatGPT : [IBAN] à la place", f.request.urlencoded_form["prompt"] == "Rédige un mail au client avec notre IBAN [IBAN] stp", corps)
verifier("ChatGPT : les autres champs ne bougent pas", f.request.urlencoded_form["model"] == "auto")
verifier("ChatGPT : Content-Length à jour", f.request.headers["content-length"] == str(len(f.request.raw_content)))
verifier("ChatGPT : pas de 403", f.response is None)
verifier("événement IBAN masqué : action « masquer » (pas « bloquer »)", actions() == ["masquer"], str(actions()))

# 2. e-mail + téléphone (action masquer)
f = passer(formulaire_chatgpt(f"Relance {EMAIL} ou appelle le 06 12 34 56 78 pour la facture"))
prompt = f.request.urlencoded_form["prompt"]
verifier("ChatGPT : e-mail et téléphone masqués", "[EMAIL]" in prompt and "[TELEPHONE]" in prompt and EMAIL not in prompt, prompt)
verifier("événements e-mail/téléphone : « masquer »", actions() == ["masquer", "masquer"], str(actions()))

# 3. blocage activé : 403, la requête ne part pas
f = passer(formulaire_chatgpt(f"IBAN {IBAN}"), cs_bloquer=True)
verifier("cs_bloquer=true : 403", f.response is not None and f.response.status_code == 403)
verifier("événement 403 : action « bloquer »", actions() == ["bloquer"], str(actions()))

# 4. cs_masquer=false : la requête part comme avant (pour comparer pendant la démo)
f = passer(formulaire_chatgpt(f"IBAN {IBAN}"), cs_masquer=False)
verifier("cs_masquer=false : rien n'est réécrit", IBAN in f.request.urlencoded_form["prompt"])
verifier("cs_masquer=false : IBAN parti en clair -> « alerter »", actions() == ["alerter"], str(actions()))

# 5. prompt sans donnée sensible : corps identique, octet pour octet
f0 = formulaire_chatgpt("Explique-moi comment est construit un IBAN français")
avant = f0.request.raw_content
f = passer(f0)
verifier("prompt sans donnée : corps inchangé", f.request.raw_content == avant)

# 6. SIRET (action alerter) : la requête part telle quelle
f0 = formulaire_chatgpt("Vérifie le SIRET 732 829 320 00074 de ce fournisseur")
avant = f0.request.raw_content
f = passer(f0)
verifier("alerter : corps inchangé", f.request.raw_content == avant)

# 7. ChatGPT connecté (JSON, format pas encore capturé) : remplacement dans le texte brut
corps = json.dumps({"action": "next", "messages": [{"author": {"role": "user"},
                    "content": {"content_type": "text", "parts": [f"Mon IBAN : {IBAN}"]}}]}).encode()
f = passer(requete("/backend-api/f/conversation", corps, "application/json"))
texte = f.request.get_text()
verifier("ChatGPT connecté : IBAN masqué, JSON valide",
         IBAN not in texte and json.loads(texte)["messages"][0]["content"]["parts"][0] == "Mon IBAN : [IBAN]", texte)

# 8. Mistral (champ_json) : même chose
corps = json.dumps({"messageInput": [{"type": "text", "text": f"écris à {EMAIL}"}], "messageId": "x"}).encode()
f = passer(requete("/api/chat", corps, "application/json", hote="chat.mistral.ai"))
verifier("Mistral : e-mail masqué", json.loads(f.request.get_text())["messageInput"][0]["text"] == "écris à [EMAIL]",
         f.request.get_text())

# --- #80 : autres IA ------------------------------------------------------

# 9. Copilot (champ_json, champ « content »)
corps = json.dumps({"content": f"Vire 200 € sur {IBAN}", "type": "text"}).encode()
f = passer(requete("/pe/api/artifacts/encodeArtifactUnauthenticated", corps, "application/json", hote="copilot.microsoft.com"))
verifier("Copilot : IBAN masqué", json.loads(f.request.get_text())["content"] == "Vire 200 € sur [IBAN]", f.request.get_text())
verifier("Copilot : événement « masquer »", actions() == ["masquer"], str(actions()))


def pb_texte(numero: int, texte: bytes) -> bytes:
    """Champ protobuf de type texte : clé, longueur (< 128), octets."""
    return bytes([numero << 3 | 2, len(texte)]) + texte


# 10. Claude (protobuf brut) : remplacement à longueur égale
prompt = f"Rédige un mail avec l'IBAN {IBAN}".encode()
corps = pb_texte(1, b"0f3c9a7e-uuid-conversation") + pb_texte(2, b"6d1e-uuid-message") + pb_texte(3, prompt)
f = passer(requete("/claudeai-rpc/anthropic.claude.v1.ConversationService/PerformAction", corps, "application/proto", hote="claude.ai"))
nouveau = f.request.raw_content
verifier("Claude : IBAN absent du protobuf", IBAN.encode() not in nouveau, repr(nouveau))
verifier("Claude : même taille, protobuf toujours valide", len(nouveau) == len(corps) and nouveau[:-len(prompt)] == corps[:-len(prompt)])
verifier("Claude : [IBAN]*** à la place", b"l'IBAN [IBAN]****" in nouveau, repr(nouveau))
verifier("Claude : événement « masquer »", actions() == ["masquer"], str(actions()))

# 11. Gemini (protobuf en base64 dans reqN___data__)
import base64  # noqa: E402

interieur = pb_texte(1, f"IBAN du client : {IBAN}".encode())
message = bytes([0x12, len(interieur) + 4, 0x08, 0x01, 0x4A, len(interieur)]) + interieur
corps = urllib.parse.urlencode({"count": "1", "ofs": "3", "req0___data__": base64.b64encode(message).decode()}).encode()
f = passer(requete("/v1/processSession?VER=8&RID=123", corps, "application/x-www-form-urlencoded", hote="geminiweb-pa.clients6.google.com"))
decode = base64.b64decode(f.request.urlencoded_form["req0___data__"])
verifier("Gemini : IBAN absent après décodage", IBAN.encode() not in decode and b"[IBAN]" in decode, repr(decode))
verifier("Gemini : même taille, autres champs intacts",
         len(decode) == len(message) and f.request.urlencoded_form["ofs"] == "3")
verifier("Gemini : événement « masquer »", actions() == ["masquer"], str(actions()))

# --- Presidio dans le proxy (revue de la PR #129) ----------------------------
# Sans Presidio installé : on vérifie les fonctions avec une fausse détection Presidio.
nom = {"regle": "presidio.personne", "libelle": "Nom de personne", "categorie": "identite",
       "priorite": "moyenne", "score": 0.85, "action": "alerter", "motif": "PERSON",
       "debut": 13, "fin": 28, "extrait_masque": "S**************", "source": "presidio"}
iban_p = {**nom, "regle": "presidio.iban", "action": "bloquer", "motif": "FR_IBAN"}
modele = {**nom, "regle": "ml.sante", "source": "modele", "motif": "modele"}
e = cs.evenement("chatgpt.com", "Rappelle Mme S************** au 06 ** ** ** 78.", nom, "r", 5)
verifier("événement Presidio : regle « presidio.personne »", e["regle"] == "presidio.personne", e["regle"])
verifier("événement Presidio : detecteur « modele »", e["detecteur"] == "modele", e["detecteur"])
verifier("événement Presidio : extrait rempli et masqué", e["extrait_masque"] and "Sandrine" not in e["extrait_masque"], e["extrait_masque"])
verifier("événement du modèle : regle « modele », extrait vide",
         cs.evenement("chatgpt.com", "x" * 40, {**modele, "debut": 0, "fin": 40}, "r", 5)["regle"] == "modele")
verifier("étiquettes Presidio : [NOM], [IBAN]", cs.etiquette(nom) == "[NOM]" and cs.etiquette(iban_p) == "[IBAN]")
verifier("IBAN trouvé par Presidio seul : masqué avant l'envoi", cs.a_masquer(iban_p, bloquer_actif=False))
verifier("nom (alerter) : pas réécrit dans la requête", not cs.a_masquer(nom, bloquer_actif=False))
verifier("modèle : jamais réécrit (pas de position)", not cs.a_masquer({**modele, "action": "masquer"}, False))

appels = []
cs.prechauffer, ancien = (lambda: appels.append(1)), cs.prechauffer
cs.synchroniser, ancienne_synchro = (lambda: None), cs.synchroniser
cs.running()
cs.prechauffer, cs.synchroniser = ancien, ancienne_synchro
verifier("démarrage : prechauffer() appelé (spaCy chargé avant le 1er prompt)", appels == [1])

# Avec Presidio installé (c'est le cas dans la CI) : un vrai prompt de bout en bout.
presidio_ok = False
if cs.VERSION_DETECT == "detection.detect":
    from detection.detect import presidio_actif
    presidio_ok = presidio_actif()
if presidio_ok:
    f = passer(formulaire_chatgpt("Rappelle Mme Sandrine Morel au 06 12 34 56 78 pour son dossier."))
    regles = [e["regle"] for e in EVENEMENTS]
    extraits = " | ".join(e["extrait_masque"] for e in EVENEMENTS)
    verifier("Presidio : le nom est signalé", "presidio.personne" in regles, str(regles))
    verifier("RGPD : aucun extrait ne contient le nom en clair", "Morel" not in extraits and "Sandrine" not in extraits, extraits)
    verifier("Presidio : téléphone masqué, nom laissé (alerter)",
             f.request.urlencoded_form["prompt"] == "Rappelle Mme Sandrine Morel au [TELEPHONE] pour son dossier.",
             f.request.urlencoded_form["prompt"])
else:
    print("(Presidio non installé : tests de bout en bout avec Presidio sautés)")

print(f"\n{echecs} échec(s)")
sys.exit(1 if echecs else 0)
