"""
Tests des 4 reconnaisseurs Presidio français (carte 25).

Lancement (depuis la racine du dépôt) :
    python -m pytest data/tests/test_presidio_fr.py -v

Les numéros sont inventés mais ont une clé de contrôle valide. Ce sont les
mêmes que les exemples de rules/m1.yaml, pour que règles et Presidio soient
testés sur les mêmes cas.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from presidio_detector import (  # noqa: E402
    LANGUE, creer_analyzer, iban_valide, nir_valide, siret_valide,
)

# (texte, valeur qui doit être trouvée)
TROUVE = {
    "FR_IBAN": [
        ("Notre IBAN FR78 1009 6180 0409 4909 3295 718 pour le virement.", "FR78 1009 6180 0409 4909 3295 718"),
        ("Virement à faire sur FR0330004008204146903345389 avant vendredi.", "FR0330004008204146903345389"),
        ("Mets à jour le RIB du salarié : FR78-1009-6180-0409-4909-3295-718", "FR78-1009-6180-0409-4909-3295-718"),
        ("IBAN : FR03.3000.4008.2041.4690.3345.389 (copié depuis le PDF)", "FR03.3000.4008.2041.4690.3345.389"),
        ("iban en minuscules fr78 1009 6180 0409 4909 3295 718 ok", "fr78 1009 6180 0409 4909 3295 718"),
    ],
    "FR_NIR": [
        ("Remplis l'attestation, n° de sécu 1 85 05 78 006 084 91.", "1 85 05 78 006 084 91"),
        ("Mutuelle : NIR 185057800608491, peux-tu vérifier ?", "185057800608491"),
        ("Patiente née en Corse : 2 92 11 2A 123 456 27, courrier CPAM.", "2 92 11 2A 123 456 27"),
        ("Numéro de sécu de la recrue : 2-88-07-33-918-892-36", "2-88-07-33-918-892-36"),
        ("sécu : 1.79.12.64.916.935.78 (pour la DPAE)", "1.79.12.64.916.935.78"),
    ],
    "FR_SIRET": [
        ("Fais une facture pour le client SIRET 732 829 320 00074.", "732 829 320 00074"),
        ("Notre fournisseur : SIRET 55201400000012, adresse à compléter.", "55201400000012"),
        ("Le bureau de poste a le SIRET 356 000 000 49837.", "356 000 000 49837"),
        ("SIRET 412.868.769.22184 à reporter sur le devis.", "412.868.769.22184"),
    ],
    "FR_PHONE": [
        ("Rappelle Mme Martin au 06 12 34 56 78 pour son dossier.", "06 12 34 56 78"),
        ("Standard du client : +33 1 23 45 67 89", "+33 1 23 45 67 89"),
        ("Mets mon numéro 07.98.76.54.32 en signature de mail.", "07.98.76.54.32"),
        ("Son portable : 06-45-78-12-90, rappelle-le demain.", "06-45-78-12-90"),
        ("Appelle le +33(0)6 11 22 33 44 avant midi.", "+33(0)6 11 22 33 44"),
        ("Joignable au 0033 6 11 22 33 44.", "0033 6 11 22 33 44"),
        ("Tél. 0612345678", "0612345678"),
    ],
}

# Textes où le reconnaisseur NE doit PAS déclencher
NE_TROUVE_PAS = {
    "FR_IBAN": [
        "Mon IBAN est FR78 1009 6180 0409 4909 3295 719, c'est bon ?",        # clé fausse
        "Un IBAN français : FR + 2 chiffres + 23 caractères.",
        "La référence de commande est FR12 ABCD 2024.",                        # trop court
        "Numéro de dossier : FR-2024-0001-3456-7788",
    ],
    "FR_NIR": [
        "Son numéro de sécu c'est 1 85 05 78 006 084 12 je crois.",           # clé fausse
        "Facture n° 1 85 13 78 006 084 91",                                    # mois 13
        "Contrat d'assurance n° 2-88-07-33-918-892-99",                        # clé fausse
        "Le numéro de sécu fait 15 chiffres : sexe, année, mois, département…",
    ],
    "FR_SIRET": [
        "SIRET 732 829 320 00075",                                             # Luhn faux
        "Un SIRET fait 14 chiffres : le SIREN (9) puis le NIC (5).",
        "Total : 123 456 789 12345 euros ? non, refais le calcul.",            # Luhn faux
        "SIRET 000 000 000 00000",
    ],
    "FR_PHONE": [
        "Le rendez-vous est le 06/12/2024 à 14h.",
        "Mets à jour vers la version 1.2.3.4.5 du paquet.",
        "Code postal 33000, ligne de bus 12 34.",
        "Commande n° 0612345678912 expédiée hier.",                            # 13 chiffres
    ],
}


@pytest.fixture(scope="module")
def analyzer():
    return creer_analyzer()


def _trouves(analyzer, texte, entite):
    return [texte[r.start:r.end] for r in analyzer.analyze(text=texte, language=LANGUE, entities=[entite])]


@pytest.mark.parametrize("entite,texte,valeur", [(e, t, v) for e, cas in TROUVE.items() for t, v in cas])
def test_trouve(analyzer, entite, texte, valeur):
    assert valeur in _trouves(analyzer, texte, entite)


@pytest.mark.parametrize("entite,texte", [(e, t) for e, cas in NE_TROUVE_PAS.items() for t in cas])
def test_ne_trouve_pas(analyzer, entite, texte):
    assert _trouves(analyzer, texte, entite) == []


def test_presidio_natif_sans_reconnaisseurs_fr():
    natif = creer_analyzer(reconnaisseurs_fr=False)
    assert not {"FR_IBAN", "FR_NIR", "FR_SIRET", "FR_PHONE"} & set(natif.get_supported_entities(LANGUE))


# Clés de contrôle seules (rapide, sans spaCy)

def test_cles_de_controle():
    assert iban_valide("FR78 1009 6180 0409 4909 3295 718")
    assert not iban_valide("FR78 1009 6180 0409 4909 3295 719")
    assert not iban_valide("DE89370400440532013000")          # IBAN valide mais pas français
    assert nir_valide("2 92 11 2A 123 456 27")                 # Corse
    assert not nir_valide("1 85 05 78 006 084 12")
    assert siret_valide("356 000 000 49837")                   # La Poste
    assert not siret_valide("73282932000075")
