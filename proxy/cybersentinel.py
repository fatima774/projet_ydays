"""
CyberSentinel · addon mitmproxy du module M1 (carte #28).

Pour chaque requête envoyée à une IA :
  1. reconnaît le site d'après rules/sites_ia.yaml (domaines + chemins) ;
  2. extrait le prompt avec la méthode du champ « extraction » de ce fichier
     (formulaire, JSON, protobuf, base64) ;
  3. appelle detect(texte) ;
  4. écrit un événement JSON par donnée trouvée dans logs/evenements.jsonl
     (format de docs/format-evenement.md) et affiche une alerte ;
  5. applique l'action : « bloquer » -> réponse 403 (avec cs_bloquer=true),
     « masquer » -> la donnée est remplacée par [IBAN], [EMAIL]… dans la
     requête avant qu'elle parte. Sans cs_bloquer, les données « bloquer »
     sont masquées aussi (mieux que de les laisser partir en clair).
     « alerter » -> la requête part telle quelle.

Lancer depuis la racine du dépôt :
    mitmweb --set http2=false -s proxy/cybersentinel.py

Pour bloquer vraiment les requêtes dont l'action est « bloquer » :
    mitmweb --set http2=false -s proxy/cybersentinel.py --set cs_bloquer=true

Voir la requête d'origine, sans masquage (ex. pour comparer pendant la démo) :
    mitmweb --set http2=false -s proxy/cybersentinel.py --set cs_masquer=false

Ajouter ou corriger un site : modifier rules/sites_ia.yaml, pas ce fichier.
Où passe le prompt sur chaque site : docs/captures-sites-ia.md
"""
from __future__ import annotations

import base64
import json
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from mitmproxy import ctx, http

RACINE = Path(__file__).resolve().parent.parent
FICHIER_EVENEMENTS = RACINE / "logs" / "evenements.jsonl"
POSTE = socket.gethostname()

# --- PyYAML n'est pas fourni avec l'installeur Windows de mitmproxy, mais ruamel.yaml l'est ---
try:
    import yaml  # noqa: F401
except ImportError:
    import types
    from ruamel.yaml import YAML

    _yaml = types.ModuleType("yaml")
    _yaml.safe_load = lambda flux: YAML(typ="safe", pure=True).load(flux)
    sys.modules["yaml"] = _yaml

# --- detect() : celle de Nolan si elle est là (detection/), sinon les règles d'Aloïs seules ---
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "rules"))
try:
    from detection.detect import detect, mask_text, prechauffer  # règles + Presidio + modèle
    VERSION_DETECT = "detection.detect"
except ImportError:
    from m1_detect import detect, mask_text  # règles M1 seules
    VERSION_DETECT = "rules.m1_detect"

    def prechauffer() -> None:
        pass

ORDRE_ACTION = {"bloquer": 3, "masquer": 2, "alerter": 1}


# ---------------------------------------------------------------------
# Extraction du prompt (méthodes appelées selon le champ « extraction »
# de rules/sites_ia.yaml ; captures : docs/captures-sites-ia.md)
# ---------------------------------------------------------------------

def textes_lisibles(brut: bytes) -> list[str]:
    """Morceaux de texte lisible (au moins 4 caractères) dans un corps binaire (protobuf)."""
    morceaux = re.findall(rb"[\x20-\x7e\xc2-\xf4\x80-\xbf]{4,}", brut)
    return [m.decode("utf-8", "ignore").strip() for m in morceaux if m.strip()]


def _chaines(valeur) -> list[str]:
    """Toutes les chaînes d'une valeur JSON. Un objet avec un champ « text » (bloc de
    message des API : {"type": "text", "text": "..."}) ne donne que ce texte."""
    if isinstance(valeur, str):
        return [valeur]
    if isinstance(valeur, list):
        return [t for v in valeur for t in _chaines(v)]
    if isinstance(valeur, dict):
        if isinstance(valeur.get("text"), str):
            return [valeur["text"]]
        return [t for v in valeur.values() for t in _chaines(v)]
    return []


def valeurs_json(donnees, chemin: str) -> list:
    """Suit un chemin du YAML dans un JSON : « content », « messageInput[].text »,
    « contents[].parts[].text ». « a | b » = on essaie les deux chemins."""
    resultats = []
    for alternative in chemin.split("|"):
        courants = [donnees]
        for morceau in alternative.strip().split("."):
            liste = morceau.endswith("[]")
            cle = morceau[:-2] if liste else morceau
            suivants = []
            for c in courants:
                v = c.get(cle) if isinstance(c, dict) and cle else c
                if v is None:
                    continue
                if liste:
                    suivants += v if isinstance(v, list) else []
                else:
                    suivants.append(v)
            courants = suivants
        resultats += courants
    return resultats


def extraire_champ_form(flow: http.HTTPFlow, site: dict) -> list[str]:
    formulaire = flow.request.urlencoded_form
    champ = site.get("champ_prompt", "prompt")
    return formulaire.get_all(champ) if formulaire else []


def extraire_champ_json(flow: http.HTTPFlow, site: dict) -> list[str]:
    try:
        corps = json.loads(flow.request.get_text(strict=False) or "{}")
    except json.JSONDecodeError:
        return []
    return [t for v in valeurs_json(corps, site.get("champ_prompt", "")) for t in _chaines(v)]


def extraire_textes_lisibles(flow: http.HTTPFlow, site: dict) -> list[str]:
    return textes_lisibles(flow.request.raw_content or b"")


def extraire_base64_textes(flow: http.HTTPFlow, site: dict) -> list[str]:
    # formulaire WebChannel (Gemini) : reqN___data__ = protobuf encodé en base64
    textes = []
    for cle, valeur in flow.request.urlencoded_form.items(multi=True):
        if cle.startswith("req") and cle.endswith("___data__"):
            try:
                brut = base64.b64decode(valeur + "==")
            except ValueError:
                continue
            textes += textes_lisibles(brut)
    return textes


def extraire_corps_entier(flow: http.HTTPFlow, site: dict) -> list[str]:
    # secours pour un format pas encore capturé
    return [flow.request.get_text(strict=False) or ""]


EXTRACTIONS = {
    "champ_form": extraire_champ_form,
    "champ_json": extraire_champ_json,
    "textes_lisibles": extraire_textes_lisibles,
    "base64_textes": extraire_base64_textes,
    "corps_entier": extraire_corps_entier,
}


# ---------------------------------------------------------------------
# Sites surveillés : lus dans rules/sites_ia.yaml
# ---------------------------------------------------------------------

FICHIER_SITES = RACINE / "rules" / "sites_ia.yaml"


def charger_sites(fichier: Path = FICHIER_SITES) -> list[dict]:
    """Sites du YAML qui ont au moins un chemin. Erreur claire si une méthode est inconnue."""
    import yaml

    with open(fichier, encoding="utf-8") as flux:
        config = yaml.safe_load(flux)
    sites = []
    for site in config.get("sites", []):
        if not site.get("chemins"):
            continue  # chemin pas encore trouvé : site pas surveillé
        for cle in ("extraction", "extraction_secours"):
            methode = site.get(cle)
            if methode is not None and methode not in EXTRACTIONS:
                raise ValueError(
                    f"{fichier.name} : site « {site.get('id')} », {cle} inconnue « {methode} » "
                    f"(possibles : {', '.join(EXTRACTIONS)})"
                )
        site.setdefault("extraction", "corps_entier")
        sites.append(site)
    return sites


SITES = charger_sites()


def domaine_ok(hote: str, domaine: str) -> bool:
    """Vrai si hote == domaine ou en est un sous-domaine (faux-claude.ai ne passe pas)."""
    return hote == domaine or hote.endswith("." + domaine)


def trouver_site(flow: http.HTTPFlow):
    """Renvoie (domaine reconnu, site du YAML), ou (None, None)."""
    hote, chemin = flow.request.pretty_host, flow.request.path
    for site in SITES:
        for domaine in site["domaines"]:
            if domaine_ok(hote, domaine) and any(chemin.startswith(c) for c in site["chemins"]):
                return domaine, site
    return None, None


def extraire_prompts(flow: http.HTTPFlow, site: dict) -> list[str]:
    """Applique la méthode « extraction » du site ; si elle ne trouve rien et que le site
    a une « extraction_secours », applique celle-ci (ex. ChatGPT connecté, pas encore capturé)."""
    textes = EXTRACTIONS[site["extraction"]](flow, site)
    if not any(t and t.strip() for t in textes) and site.get("extraction_secours"):
        textes = EXTRACTIONS[site["extraction_secours"]](flow, site)
    return textes


# ---------------------------------------------------------------------
# Masquage avant envoi (carte S3·05, #79) : la donnée est remplacée par
# une étiquette lisible ([IBAN], [EMAIL]…) dans la requête qui part vers
# l'IA, pour que l'IA puisse quand même répondre.
# ---------------------------------------------------------------------

def zone_precise(f: dict) -> bool:
    """Vrai pour les règles et Presidio, qui donnent la position exacte de la donnée.
    Faux pour le modèle, qui classe tout le prompt (debut=0, fin=len(texte))."""
    return f.get("source", "regle") != "modele" and f.get("motif") != "modele"


def etiquette(f: dict) -> str:
    """Texte mis à la place de la donnée : [IBAN], [CARTE_BANCAIRE], [EMAIL], [NOM]…
    Presidio : « presidio.email » -> [EMAIL], « presidio.personne » -> [NOM]."""
    regle = f["regle"].removeprefix("presidio.")
    return "[NOM]" if regle == "personne" else f"[{regle.upper()}]"


def a_masquer(f: dict, bloquer_actif: bool) -> bool:
    """« masquer » : toujours. « bloquer » : seulement si le blocage est désactivé
    (sinon la requête part en 403, inutile de la réécrire). « alerter » : jamais."""
    if not zone_precise(f):
        return False  # le modèle ne donne pas la position exacte de la donnée
    return f.get("action") == "masquer" or (f.get("action") == "bloquer" and not bloquer_actif)


def nom_regle(f: dict) -> str:
    """Champ « regle » de l'événement : m1.iban, presidio.personne, ou modele."""
    source = f.get("source", "regle")
    if source == "regle":
        return f"m1.{f['regle']}"
    if source == "presidio":
        return f["regle"]  # déjà préfixé : presidio.personne, presidio.iban…
    return "modele"


def remplacer_tout(texte: str, remplacements: dict[str, str]) -> str:
    # les plus longues d'abord : un numéro contenu dans un autre ne casse pas le remplacement
    for valeur in sorted(remplacements, key=len, reverse=True):
        texte = texte.replace(valeur, remplacements[valeur])
    return texte


def _remplacer_json(valeur, remplacements: dict[str, str]):
    if isinstance(valeur, str):
        return remplacer_tout(valeur, remplacements)
    if isinstance(valeur, list):
        return [_remplacer_json(v, remplacements) for v in valeur]
    if isinstance(valeur, dict):
        return {k: _remplacer_json(v, remplacements) for k, v in valeur.items()}
    return valeur


def reecrire_requete(flow: http.HTTPFlow, site: dict, remplacements: dict[str, str]) -> bool:
    """Remplace chaque donnée par son étiquette dans le corps de la requête, selon le
    format du site. mitmproxy recalcule Content-Length quand on change le corps.
    Renvoie False si le format ne permet pas de réécrire sans casser la requête."""
    if not remplacements:
        return False
    methode = site["extraction"]
    if methode == "champ_form" and flow.request.urlencoded_form:
        # tous les champs, pas seulement « prompt » : si le texte est recopié ailleurs, il est masqué aussi
        formulaire = flow.request.urlencoded_form
        flow.request.urlencoded_form = [
            (cle, remplacer_tout(valeur, remplacements)) for cle, valeur in formulaire.items(multi=True)
        ]
        return True
    if methode == "champ_json":
        try:
            corps = json.loads(flow.request.get_text(strict=False) or "")
        except json.JSONDecodeError:
            corps = None
        if corps is not None:
            flow.request.text = json.dumps(_remplacer_json(corps, remplacements), ensure_ascii=False)
            return True
    if methode in ("champ_form", "champ_json", "corps_entier"):
        # secours (ex. ChatGPT connecté, format pas encore capturé) : remplacement dans le texte brut
        texte = flow.request.get_text(strict=False)
        if texte is None:
            return False
        nouveau = remplacer_tout(texte, remplacements)
        if nouveau != texte:
            flow.request.text = nouveau
        return all(v not in nouveau for v in remplacements)
    if methode == "textes_lisibles":
        # protobuf (Claude) : remplacement à longueur égale, les longueurs du message restent justes
        brut = flow.request.raw_content or b""
        nouveau = remplacer_binaire(brut, remplacements)
        if nouveau != brut:
            flow.request.content = nouveau
        return all(v.encode("utf-8") not in nouveau for v in remplacements)
    if methode == "base64_textes" and flow.request.urlencoded_form:
        # WebChannel (Gemini) : on décode chaque reqN___data__, on remplace à longueur égale, on réencode
        champs, ok = [], True
        for cle, valeur in flow.request.urlencoded_form.items(multi=True):
            if cle.startswith("req") and cle.endswith("___data__"):
                nouvelle = _remplacer_base64(valeur, remplacements)
                if nouvelle is None:
                    ok = False  # base64 inhabituel : on ne touche pas à ce champ
                else:
                    valeur = nouvelle
            champs.append((cle, valeur))
        flow.request.urlencoded_form = champs
        return ok and all(
            v.encode("utf-8") not in base64.b64decode(val + "==")
            for cle, val in champs if cle.startswith("req") and cle.endswith("___data__")
            for v in remplacements
        )
    return False


def meme_longueur(valeur: str, etiquette_: str) -> bytes:
    """Remplaçant de même taille en octets que la donnée (protobuf : la longueur est écrite
    devant chaque texte). Ex. IBAN de 33 octets -> « [IBAN]*************************** »."""
    taille = len(valeur.encode("utf-8"))
    debut = etiquette_.encode("utf-8")
    return (debut + b"*" * taille)[:taille] if len(debut) <= taille else b"*" * taille


def remplacer_binaire(brut: bytes, remplacements: dict[str, str]) -> bytes:
    for valeur in sorted(remplacements, key=len, reverse=True):
        brut = brut.replace(valeur.encode("utf-8"), meme_longueur(valeur, remplacements[valeur]))
    return brut


def _remplacer_base64(valeur: str, remplacements: dict[str, str]):
    """Renvoie le champ base64 avec les données remplacées, ou None si on ne sait pas le réécrire
    à l'identique (alphabet ou remplissage inhabituel)."""
    try:
        brut = base64.b64decode(valeur + "==", validate=False)
    except ValueError:
        return None
    if base64.b64encode(brut).decode().rstrip("=") != valeur.rstrip("="):
        return None  # pas du base64 standard : réencoder changerait autre chose
    nouveau = remplacer_binaire(brut, remplacements)
    if nouveau == brut:
        return valeur
    encode = base64.b64encode(nouveau).decode()
    return encode if valeur.endswith("=") else encode.rstrip("=")


# ---------------------------------------------------------------------
# Événement (docs/format-evenement.md)
# ---------------------------------------------------------------------

def extrait_autour(texte_masque: str, debut: int, fin: int, largeur: int = 200) -> str:
    """Contexte d'au plus `largeur` caractères autour de la donnée, dans le texte déjà masqué."""
    marge = max(0, (largeur - (fin - debut)) // 2)
    a, b = max(0, debut - marge), min(len(texte_masque), fin + marge)
    extrait = texte_masque[a:b][:largeur - 2]  # place pour les 2 « … »
    return ("…" if a > 0 else "") + extrait + ("…" if b < len(texte_masque) else "")


def evenement(site: str, texte_masque: str, f: dict, requete_id: str, latence_ms: int) -> dict:
    """Un événement pour une donnée trouvée. `texte_masque` = le prompt avec TOUTES ses données masquées."""
    return {
        "id": str(uuid.uuid4()),
        "requete_id": requete_id,
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source": {"poste": POSTE, "module": "M1"},
        "site_ia": site,
        "type_donnee": f.get("libelle", f.get("regle")),
        "regle": nom_regle(f),
        # Presidio est un modèle (NER spaCy) : « modele », comme le classifieur
        "detecteur": "regle" if f.get("source", "regle") == "regle" else "modele",
        "score": f.get("score"),
        "etiquette": f.get("categorie"),
        "explication": f"{f.get('libelle')} détecté dans le prompt envoyé à {site}.",
        "action": f.get("action"),
        "extrait_masque": extrait_autour(texte_masque, f["debut"], f["fin"]) if zone_precise(f) else "",
        "version_modele": VERSION_DETECT,
        "latence_ms": latence_ms,
    }


def ecrire(evenements: list[dict]) -> None:
    FICHIER_EVENEMENTS.parent.mkdir(exist_ok=True)
    with open(FICHIER_EVENEMENTS, "a", encoding="utf-8") as fichier:
        for e in evenements:
            fichier.write(json.dumps(e, ensure_ascii=False) + "\n")

# urllib sans proxy : l'envoi vers l'API ne doit pas repasser par mitmproxy
SANS_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


FICHIER_ENVOYES = RACINE / "logs" / "envoyes.txt"   # id des événements que l'API a enregistrés
FICHIER_REFUSES = RACINE / "logs" / "refuses.txt"   # id que l'API refuse (400) : on ne les renvoie plus
VERROU_ENVOI = threading.Lock()  # un seul envoi à la fois : jamais deux fois le même événement
_deja_traites: set[str] | None = None


def _lire_ids(fichier: Path) -> set[str]:
    try:
        return {ligne.strip() for ligne in open(fichier, encoding="utf-8") if ligne.strip()}
    except FileNotFoundError:
        return set()


def _noter(fichier: Path, ids: list[str]) -> None:
    fichier.parent.mkdir(exist_ok=True)
    with open(fichier, "a", encoding="utf-8") as flux:
        flux.writelines(i + "\n" for i in ids)
    _deja_traites.update(ids)


def en_attente() -> list[dict]:
    """Événements de logs/evenements.jsonl que l'API n'a pas encore (ni envoyés, ni refusés)."""
    global _deja_traites
    if _deja_traites is None:
        _deja_traites = _lire_ids(FICHIER_ENVOYES) | _lire_ids(FICHIER_REFUSES)
    attente, vus = [], set()
    try:
        with open(FICHIER_EVENEMENTS, encoding="utf-8") as flux:
            for ligne in flux:
                try:
                    e = json.loads(ligne)
                except json.JSONDecodeError:
                    continue  # ligne abîmée (proxy coupé pendant l'écriture)
                id_ = e.get("id") if isinstance(e, dict) else None
                if id_ and id_ not in _deja_traites and id_ not in vus:
                    vus.add(id_)
                    attente.append(e)
    except FileNotFoundError:
        pass
    return attente


def _poster(adresse: str, paquet: list[dict]) -> int:
    """POST /events. Renvoie le code HTTP ; lève OSError si l'API est injoignable."""
    requete = urllib.request.Request(
        adresse + "/events",
        data=json.dumps(paquet, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with SANS_PROXY.open(requete, timeout=2) as reponse:
            return reponse.status
    except urllib.error.HTTPError as erreur:  # l'API a répondu, mais refuse (400, 409, 500…)
        details = erreur.read().decode("utf-8", "ignore")[:300]
        if erreur.code != 409:
            ctx.log.warn(f"[CyberSentinel] API a refusé ({erreur.code}) : {details}")
        return erreur.code


def synchroniser() -> None:
    """Envoie à l'API (POST /events) tous les événements du fichier qu'elle n'a pas encore :
    ceux de la requête qui vient d'arriver ET ceux restés quand l'API était éteinte (#124).
    Sans doublon : chaque id enregistré par l'API est noté dans logs/envoyes.txt."""
    adresse = ctx.options.cs_api.rstrip("/")
    if not adresse:
        return  # --set cs_api= : envoi désactivé, fichier seul
    with VERROU_ENVOI:
        attente = en_attente()
        avant = len(_deja_traites)
        for i in range(0, len(attente), 50):  # l'API accepte 50 événements max par envoi
            paquet = attente[i:i + 50]
            try:
                code = _poster(adresse, paquet)
                if code == 409:
                    # au moins un id est déjà en base (envoyé avant que envoyes.txt existe) :
                    # tout le paquet est refusé, on renvoie un par un
                    for e in paquet:
                        code_e = _poster(adresse, [e])
                        if code_e in (200, 201, 409):  # 409 = déjà en base : rien à refaire
                            _noter(FICHIER_ENVOYES, [e["id"]])
                        elif 400 <= code_e < 500:
                            _noter(FICHIER_REFUSES, [e["id"]])
                elif 200 <= code < 300:
                    _noter(FICHIER_ENVOYES, [e["id"] for e in paquet])
                elif 400 <= code < 500 and len(paquet) == 1:
                    _noter(FICHIER_REFUSES, [paquet[0]["id"]])
                elif 400 <= code < 500:
                    # un événement invalide fait refuser tout le paquet : on isole le fautif
                    for e in paquet:
                        code_e = _poster(adresse, [e])
                        _noter(FICHIER_ENVOYES if code_e in (200, 201, 409) else FICHIER_REFUSES, [e["id"]])
                # 5xx : erreur de l'API, on réessaiera à la prochaine requête
            except (urllib.error.URLError, TimeoutError, OSError) as erreur:  # API éteinte, mauvaise adresse…
                ctx.log.warn(
                    f"[CyberSentinel] API injoignable ({erreur}) : {len(attente) - i} événement(s) "
                    "en attente dans logs/evenements.jsonl, renvoyés dès que l'API répond"
                )
                return  # inutile d'essayer les paquets suivants
        if len(_deja_traites) > avant:
            ctx.log.info(f"[CyberSentinel] API : {len(_deja_traites) - avant} événement(s) traité(s) par l'API")


# ---------------------------------------------------------------------
# Hooks mitmproxy
# ---------------------------------------------------------------------

def load(loader) -> None:
    loader.add_option("cs_bloquer", bool, False, "Bloquer les requêtes dont l'action est « bloquer »")
    loader.add_option("cs_api", str, "http://localhost:3000", "Adresse de l'API CyberSentinel (vide = pas d'envoi)")
    loader.add_option(
        "cs_masquer", bool, True,
        "Remplacer les données « masquer » (et « bloquer » si cs_bloquer=false) par [IBAN], [EMAIL]… avant l'envoi",
    )
    ctx.log.info(
        f"[CyberSentinel] {len(SITES)} site(s) surveillé(s) d'après {FICHIER_SITES.name} : "
        + ", ".join(s["id"] for s in SITES)
    )


def running() -> None:
    # Presidio charge spaCy (quelques secondes) au premier appel : on le fait maintenant,
    # sinon le premier prompt bloquerait toutes les requêtes du navigateur (docs/detect.md)
    t0 = time.perf_counter()
    prechauffer()
    ctx.log.info(f"[CyberSentinel] détection prête en {time.perf_counter() - t0:.1f} s")
    # au démarrage : renvoyer ce qui est resté dans le fichier la dernière fois (API éteinte)
    threading.Thread(target=synchroniser, daemon=True).start()


def request(flow: http.HTTPFlow) -> None:
    if flow.request.method != "POST":
        return
    site, config_site = trouver_site(flow)
    if site is None:
        return

    t0 = time.perf_counter()
    trouves = []  # (prompt masqué, détection)
    remplacements = {}  # donnée en clair -> étiquette ([IBAN]…) à mettre dans la requête
    for prompt in extraire_prompts(flow, config_site):
        if prompt and prompt.strip():
            resultats = detect(prompt)
            for f in resultats:
                if a_masquer(f, ctx.options.cs_bloquer):
                    remplacements[prompt[f["debut"]:f["fin"]]] = etiquette(f)
            # RGPD : on masque toutes les données du prompt avant d'en garder un extrait
            # (le masquage garde la longueur, donc debut/fin restent valables)
            # (règles ET Presidio : un nom trouvé par Presidio ne doit pas rester en clair dans
            # l'extrait d'une autre donnée)
            masque = mask_text(prompt, [f for f in resultats if zone_precise(f)])
            trouves += [(masque, f) for f in resultats]
    latence_ms = round((time.perf_counter() - t0) * 1000)
    if not trouves:
        return

    # 1. on applique l'action d'abord, pour que l'événement dise ce qui s'est VRAIMENT passé
    bloque = ctx.options.cs_bloquer and any(f.get("action") == "bloquer" for _, f in trouves)
    masque_ok = False
    if bloque:
        flow.response = http.Response.make(
            403,
            "CyberSentinel : requête bloquée, elle contient une donnée sensible.",
            {"Content-Type": "text/plain; charset=utf-8"},
        )
    elif remplacements and ctx.options.cs_masquer:
        masque_ok = reecrire_requete(flow, config_site, remplacements)
        if not masque_ok:
            ctx.log.error(
                f"[CyberSentinel] {site} : masquage impossible pour le format « {config_site['extraction']} », "
                "la requête part en clair (utiliser --set cs_bloquer=true pour la bloquer)"
            )

    def action_appliquee(f: dict) -> str:
        if bloque:
            return "bloquer"   # 403 : rien n'est parti
        if masque_ok and a_masquer(f, ctx.options.cs_bloquer):
            return "masquer"   # remplacée par [IBAN]… dans la requête envoyée
        return "alerter"       # la donnée est partie telle quelle

    # 2. événements : « action » = action appliquée (et non celle prévue par la règle)
    requete_id = str(uuid.uuid4())
    evenements = []
    for m, f in trouves:
        e = evenement(site, m, {**f, "action": action_appliquee(f)}, requete_id, latence_ms)
        if e["action"] != f.get("action"):
            e["explication"] += f" Action prévue par la règle : {f.get('action')}, appliquée : {e['action']}."
        evenements.append(e)
    ecrire(evenements)
    # envoi dans un fil à part : le proxy n'attend jamais l'API
    threading.Thread(target=synchroniser, daemon=True).start()

    action = max((e["action"] for e in evenements), key=lambda a: ORDRE_ACTION.get(a, 0))
    ctx.log.warn(f"[CyberSentinel] {site} : {len(evenements)} donnée(s) sensible(s), action appliquée « {action} »")
    for e in evenements:
        ctx.log.warn(f"   - {e['type_donnee']} ({e['action']}) : {e['extrait_masque']}")
    if masque_ok:
        ctx.log.warn(
            f"[CyberSentinel] {site} : requête réécrite, {len(remplacements)} donnée(s) remplacée(s) par "
            + ", ".join(sorted(set(remplacements.values())))
        )
