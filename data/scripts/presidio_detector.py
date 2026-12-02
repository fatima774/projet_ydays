"""
Configuration de Microsoft Presidio pour analyser des textes en français.

Presidio = moteur de détection de données personnelles (PII).
Il combine :
  - des recognizers à base de règles (regex + checksum) : IBAN, e-mail, IP...
  - un modèle NER spaCy (ici fr_core_news_lg) : noms de personnes, lieux, organisations.

Presidio ne connaît pas les formats français. On lui ajoute 4 reconnaisseurs
(carte 25), chacun avec sa clé de contrôle pour éviter les faux positifs :

  FR_IBAN    IBAN français, collé, avec espaces ou avec tirets   (clé modulo 97)
  FR_NIR     n° de sécurité sociale (Corse 2A/2B comprise)       (clé = 97 - NIR mod 97)
  FR_SIRET   SIRET, 14 chiffres                                  (Luhn, règle La Poste)
  FR_PHONE   téléphone français : 06 12 34 56 78, +33 6…, 0033…  (format seul)

creer_analyzer(reconnaisseurs_fr=False) redonne Presidio « tel quel »,
pour comparer avec les mesures de départ.

Tests : python -m pytest data/tests/test_presidio_fr.py
"""

import re
import time

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.nlp_engine import NlpEngineProvider

LANGUE = "fr"
MODELE_SPACY = "fr_core_news_lg"

# Séparateur accepté entre les blocs de chiffres : espace, point ou tiret (facultatif).
_SEP = r"[ .\-]?"


# ---------------------------------------------------------------- clés de contrôle

def _chiffres(valeur: str) -> str:
    return "".join(c for c in valeur if c.isdigit())


def luhn_ok(valeur: str) -> bool:
    chiffres = _chiffres(valeur)
    total = 0
    for i, c in enumerate(reversed(chiffres)):
        d = int(c) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return bool(chiffres) and total % 10 == 0


def iban_valide(valeur: str) -> bool:
    iban = re.sub(r"[\s.\-]", "", valeur).upper()
    if len(iban) != 27 or not iban.startswith("FR") or not iban[2:4].isdigit():
        return False
    reordonne = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in reordonne)) % 97 == 1


def nir_valide(valeur: str) -> bool:
    nir = re.sub(r"[\s.\-]", "", valeur).upper()
    if len(nir) != 15:
        return False
    corps, cle = nir[:13], nir[13:]
    corps = corps.replace("2A", "19").replace("2B", "18")  # Corse : convention officielle
    if not (corps.isdigit() and cle.isdigit()):
        return False
    return 97 - int(corps) % 97 == int(cle)


def siret_valide(valeur: str) -> bool:
    chiffres = _chiffres(valeur)
    if len(chiffres) != 14 or len(set(chiffres)) == 1:  # 00000000000000 n'est pas un SIRET
        return False
    if chiffres.startswith("356000000"):  # La Poste : somme des chiffres multiple de 5
        return sum(map(int, chiffres)) % 5 == 0
    return luhn_ok(chiffres)


# ---------------------------------------------------------------- reconnaisseurs

class _ReconnaisseurValide(PatternRecognizer):
    """PatternRecognizer qui rejette une correspondance si sa clé de contrôle est fausse."""

    validation = staticmethod(lambda valeur: True)

    def validate_result(self, pattern_text: str):
        # True -> score porté à 1.0 ; False -> détection supprimée par Presidio.
        return self.validation(pattern_text)


class IbanFrRecognizer(_ReconnaisseurValide):
    validation = staticmethod(iban_valide)

    def __init__(self):
        super().__init__(
            supported_entity="FR_IBAN",
            supported_language=LANGUE,
            name="IbanFrRecognizer",
            patterns=[Pattern(
                "iban_fr",
                # FR + 2 chiffres de clé + 23 caractères, par blocs de 4 séparés ou non
                r"(?i)\bFR\d{2}(?:" + _SEP + r"[0-9A-Z]{4}){5}" + _SEP + r"[0-9A-Z]{3}\b",
                0.5,
            )],
            context=["iban", "rib", "virement", "compte", "bancaire", "banque"],
        )


class NirRecognizer(_ReconnaisseurValide):
    validation = staticmethod(nir_valide)

    def __init__(self):
        super().__init__(
            supported_entity="FR_NIR",
            supported_language=LANGUE,
            name="NirRecognizer",
            patterns=[Pattern(
                "nir",
                # sexe, année, mois (01-12, ou 20-99 pour les cas spéciaux), département
                # (2 chiffres, 2A, 2B), commune, n° d'ordre, clé
                r"(?i)\b[1-478]" + _SEP + r"\d{2}" + _SEP + r"(?:0[1-9]|1[0-2]|[2-9]\d)" + _SEP
                + r"(?:\d{2}|2A|2B)" + _SEP + r"\d{3}" + _SEP + r"\d{3}" + _SEP + r"\d{2}\b",
                0.5,
            )],
            context=["sécu", "secu", "sécurité sociale", "securite sociale", "nir", "insee",
                     "carte vitale", "assuré", "assure"],
        )


class SiretRecognizer(_ReconnaisseurValide):
    validation = staticmethod(siret_valide)

    def __init__(self):
        super().__init__(
            supported_entity="FR_SIRET",
            supported_language=LANGUE,
            name="SiretRecognizer",
            patterns=[Pattern(
                "siret",
                # SIREN (3 x 3 chiffres) + NIC (5 chiffres)
                r"\b\d{3}" + _SEP + r"\d{3}" + _SEP + r"\d{3}" + _SEP + r"\d{5}\b",
                0.3,  # 1 suite de 14 chiffres sur 10 passe Luhn : le contexte compte
            )],
            context=["siret", "siren", "entreprise", "société", "societe", "établissement", "kbis"],
        )


class TelephoneFrRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="FR_PHONE",
            supported_language=LANGUE,
            name="TelephoneFrRecognizer",
            patterns=[
                Pattern("tel_fr_national", r"(?<![\d+])0[1-9](?:" + _SEP + r"\d{2}){4}(?!\d)", 0.6),
                Pattern("tel_fr_international",
                        r"(?<![\d+])(?:\+|00)33" + _SEP + r"(?:\(0\))?" + _SEP + r"[1-9](?:" + _SEP + r"\d{2}){4}(?!\d)",
                        0.7),
            ],
            context=["tél", "tel", "téléphone", "telephone", "portable", "mobile", "appeler", "numéro"],
        )


def liste_reconnaisseurs_fr() -> list[PatternRecognizer]:
    return [IbanFrRecognizer(), NirRecognizer(), SiretRecognizer(), TelephoneFrRecognizer()]


ENTITES_FR = {"FR_IBAN", "FR_NIR", "FR_SIRET", "FR_PHONE"}


# ---------------------------------------------------------------- moteur

def creer_analyzer(reconnaisseurs_fr: bool = True) -> AnalyzerEngine:
    """Crée un AnalyzerEngine Presidio configuré pour le français.

    reconnaisseurs_fr=False : Presidio natif, sans les 4 reconnaisseurs français.
    """
    configuration_nlp = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": LANGUE, "model_name": MODELE_SPACY}],
    }
    moteur_nlp = NlpEngineProvider(nlp_configuration=configuration_nlp).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=moteur_nlp, supported_languages=[LANGUE])
    if reconnaisseurs_fr:
        for r in liste_reconnaisseurs_fr():
            analyzer.registry.add_recognizer(r)
    return analyzer


def analyser(analyzer: AnalyzerEngine, texte: str):
    """
    Analyse un texte et renvoie (liste des entités détectées, temps en ms).
    Chaque entité = dict {type, texte, debut, fin, score}.
    """
    debut = time.perf_counter()
    resultats = analyzer.analyze(text=texte, language=LANGUE)
    duree_ms = (time.perf_counter() - debut) * 1000

    entites = [
        {
            "type": r.entity_type,
            "texte": texte[r.start:r.end],
            "debut": r.start,
            "fin": r.end,
            "score": round(r.score, 2),
        }
        for r in sorted(resultats, key=lambda r: r.start)
    ]
    return entites, duree_ms


if __name__ == "__main__":
    # Démo sur un prompt français avec des données FICTIVES (clés de contrôle valides).
    analyzer = creer_analyzer()

    print("Entités supportées en français :")
    print(sorted(analyzer.get_supported_entities(language=LANGUE)))
    print()

    prompt = (
        "Bonjour, je suis Marie Dupont, j'habite à Lyon. "
        "Peux-tu rédiger un mail pour mon banquier ? Mon IBAN est "
        "FR78-1009-6180-0409-4909-3295-718, mon n° de sécu 1 85 05 78 006 084 91, "
        "le SIRET de ma société 732 829 320 00074 et mon téléphone +33 6 12 34 56 78."
    )
    print("Prompt :", prompt)
    print()

    # 1er appel = "à froid" (chargements internes), on mesure aussi un 2e appel.
    entites, t1 = analyser(analyzer, prompt)
    _, t2 = analyser(analyzer, prompt)

    for e in entites:
        print(f"  {e['type']:<15} score={e['score']:<5} -> {e['texte']!r}")
    print()
    print(f"Temps : 1er appel {t1:.1f} ms | 2e appel {t2:.1f} ms")
