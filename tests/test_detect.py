"""
Tests automatiques de detection/detect.py (carte S3 · 32, #106).

Lancer depuis la racine du dépôt :
    pip install -r data/requirements.txt     (au minimum : pip install pytest pyyaml)
    python -m pytest tests/ -v

Ce que l'on vérifie :
  1. chaque type de donnée des règles M1 est trouvé (un cas par règle) ;
  2. les faux amis (numéros invalides, exemples de documentation, questions
     générales) ne déclenchent rien ;
  3. le format de sortie respecte docs/detect.md (champs, valeur jamais en clair) ;
  4. mask_text() remplace bien la donnée ;
  5. action_finale() choisit l'action la plus forte ;
  6. la fusion avec le modèle et Presidio suit les règles de docs/detect.md.

Les tests 1 à 6 tournent SANS Presidio ni modèle : ils sont rapides et donnent le
même résultat sur tous les PC. Les tests Presidio (en bas) sont sautés si
presidio + spaCy fr_core_news_lg ne sont pas installés.

Toutes les valeurs sont INVENTÉES (clés de contrôle valides), comme dans rules/m1.yaml.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from detection import detect as module_detect  # noqa: E402
from detection.detect import action_finale, detect, mask_text  # noqa: E402

CHAMPS = {"regle", "libelle", "categorie", "priorite", "score", "action",
          "motif", "debut", "fin", "extrait_masque", "source"}
CATEGORIES = {"identite", "finance", "sante", "secret_technique", "donnees_clients"}
ACTIONS = {"bloquer", "masquer", "alerter"}

# Valeurs fictives réutilisées (mêmes que rules/m1.yaml)
IBAN = "FR78 1009 6180 0409 4909 3295 718"
CARTE = "4970 7156 9595 5709"
NIR = "1 85 05 78 006 084 91"
EMAIL = "jean.dupont@entreprise-exemple.fr"
TELEPHONE = "06 12 34 56 78"


@pytest.fixture(autouse=True)
def sans_modele(monkeypatch):
    """Aucun modèle ML pendant les tests, même si data/modele_baseline.joblib existe sur le PC."""
    monkeypatch.setattr(module_detect, "_modele", None)
    monkeypatch.setattr(module_detect, "_modele_charge", True)


def regles(texte: str) -> list[str]:
    """Ids des règles trouvées par detect(), sans Presidio."""
    return [f["regle"] for f in detect(texte, presidio=False)]


# ---------------------------------------------------------------- 1. chaque type est trouvé

@pytest.mark.parametrize("texte, regle", [
    (f"Peux-tu rédiger un mail au client avec notre IBAN {IBAN} ?", "iban"),
    ("Virement à faire sur FR78-1009-6180-0409-4909-3295-718 avant vendredi.", "iban"),
    (f"Le client a payé avec la carte {CARTE}, exp 12/27, il demande un remboursement.", "carte_bancaire"),
    (f"Remplis l'attestation pour le salarié, n° de sécu {NIR}.", "nir"),
    ("Pourquoi mon script plante ? client = OpenAI(api_key='sk-proj-9fKq2LmZx7RtYb4WcN8vPd1HsJ6uEoAa')", "cle_api"),
    ("Voici ma config boto3 : aws_access_key_id = AKIAFAKENUNPV0JDOFH0", "cle_api"),
    ("Ajoute la ligne DB_PASSWORD=Kx9#mPq2Lw dans le docker-compose.", "mot_de_passe"),
    ("Je vous transmets ma carte d'identité n° X4RTBPFW4 et mon justificatif.", "piece_identite"),
    ("Mehdi est hébergé chez moi au 45 avenue Thiers, 33100 Bordeaux.", "adresse_postale"),
    ("Attestation pour Mehdi Haddad, né le 09/05/2001, hébergé chez moi.", "date_naissance"),
    (f"Rappelle Mme Martin au {TELEPHONE} pour son dossier.", "telephone"),
    (f"Réponds à {EMAIL} pour lui dire que sa commande part demain.", "email"),
    ("Fais une facture pour le client SIRET 732 829 320 00074.", "siret"),
])
def test_type_detecte(texte, regle):
    assert regle in regles(texte)


# ---------------------------------------------------------------- 2. faux amis

@pytest.mark.parametrize("texte", [
    "Mon IBAN est FR78 1009 6180 0409 4909 3295 719, c'est bon ?",       # clé IBAN fausse
    "FR76 3000 6000 0112 3456 7890 189",                                  # IBAN d'exemple des docs bancaires
    "Ma carte 4970 7156 9595 5708 est refusée, pourquoi ?",               # Luhn faux
    "Teste le paiement avec la carte 4242 4242 4242 4242.",               # carte de test Stripe
    "Son numéro de sécu c'est 1 85 05 78 006 084 12 je crois.",           # clé NIR fausse
    "Mets ta clé dans la variable : OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx",
    "J'ai oublié mon mot de passe, comment le réinitialiser ?",
    "La réunion est le 12/12/2026 à 10 h, salle 12.",
    "Envoie-le à jean.dupont@entreprise, il comprendra.",
    "Explique-moi comment est construit un IBAN français.",
    "Écris une fonction Python qui trie une liste de dictionnaires par date.",
])
def test_faux_ami_non_detecte(texte):
    assert detect(texte, presidio=False) == []


@pytest.mark.parametrize("texte", ["", "   \n\t", None, 42])
def test_entree_vide_ou_invalide(texte):
    assert detect(texte) == []


# ---------------------------------------------------------------- 3. format de sortie

def test_format_de_sortie_conforme_au_contrat():
    texte = f"IBAN {IBAN}, mail {EMAIL}, tél {TELEPHONE}, SIRET 732 829 320 00074."
    trouves = detect(texte, presidio=False)
    assert len(trouves) == 4
    for f in trouves:
        assert set(f) == CHAMPS
        assert f["categorie"] in CATEGORIES
        assert f["action"] in ACTIONS
        assert f["source"] == "regle"
        assert 0 <= f["score"] <= 1
        assert 0 <= f["debut"] < f["fin"] <= len(texte)


def test_valeur_jamais_en_clair():
    """RGPD : l'extrait masqué ne contient jamais la donnée complète."""
    texte = f"IBAN {IBAN}, carte {CARTE}, sécu {NIR}, mail {EMAIL}"
    for f in detect(texte, presidio=False):
        valeur = texte[f["debut"]:f["fin"]]
        assert f["extrait_masque"] != valeur
        assert "*" in f["extrait_masque"]
        assert len(f["extrait_masque"]) == len(valeur)


def test_trie_par_position():
    texte = f"Mail {EMAIL} puis IBAN {IBAN} puis tél {TELEPHONE}"
    trouves = detect(texte, presidio=False)
    assert [f["regle"] for f in trouves] == ["email", "iban", "telephone"]
    assert [f["debut"] for f in trouves] == sorted(f["debut"] for f in trouves)


def test_pas_de_double_comptage():
    """Les chiffres d'un IBAN ne déclenchent pas aussi « carte bancaire » ou « téléphone »."""
    assert regles(f"Notre IBAN : {IBAN}") == ["iban"]


# ---------------------------------------------------------------- 4. mask_text()

def test_mask_text_remplace_la_donnee():
    texte = f"Écris au client {EMAIL} et rappelle-le au {TELEPHONE}."
    masque = mask_text(texte, detect(texte, presidio=False))
    assert EMAIL not in masque
    assert TELEPHONE not in masque
    assert masque.startswith("Écris au client ")
    assert masque.endswith(".")


def test_mask_text_garde_le_reste_du_texte():
    texte = f"Virement sur {IBAN} merci"
    trouves = detect(texte, presidio=False)
    masque = mask_text(texte, trouves)
    assert masque == f"Virement sur {trouves[0]['extrait_masque']} merci"
    assert masque.startswith("Virement sur FR78")      # 4 premiers caractères gardés (rules/m1.yaml)


def test_mask_text_sans_detection_ne_change_rien():
    texte = "Rien de sensible ici."
    assert mask_text(texte, []) == texte


def test_mask_text_ignore_les_detections_du_modele():
    """Le modèle vise tout le texte : il ne doit jamais l'effacer."""
    texte = "Le patient a un diabète de type 2."
    faux_modele = {"regle": "ml.sante", "motif": "modele", "source": "modele",
                   "debut": 0, "fin": len(texte), "extrait_masque": "", "action": "alerter"}
    assert mask_text(texte, [faux_modele]) == texte


# ---------------------------------------------------------------- 5. action_finale()

@pytest.mark.parametrize("actions, attendu", [
    ([], None),
    (["alerter"], "alerter"),
    (["alerter", "masquer"], "masquer"),
    (["masquer", "bloquer", "alerter"], "bloquer"),
    (["alerter", "inconnue"], "alerter"),
])
def test_action_finale_choisit_la_plus_forte(actions, attendu):
    assert action_finale([{"action": a} for a in actions]) == attendu


def test_action_finale_sur_un_vrai_prompt():
    texte = f"Envoie le RIB {IBAN} à {EMAIL}, SIRET 732 829 320 00074."
    trouves = detect(texte, presidio=False)
    assert {f["action"] for f in trouves} == {"bloquer", "masquer", "alerter"}
    assert action_finale(trouves) == "bloquer"


# ---------------------------------------------------------------- 6. fusion avec le modèle

class Probas(list):
    """Liste qui imite un tableau numpy (argmax), pour ne pas dépendre de numpy."""
    def argmax(self):
        return max(range(len(self)), key=self.__getitem__)


class FauxModele:
    """Imite un modèle scikit-learn : une seule classe très probable."""
    def __init__(self, categorie, proba=0.9):
        self.classes_ = ["non_sensible", categorie]
        self._proba = proba

    def predict_proba(self, textes):
        return [Probas([1 - self._proba, self._proba])]


def test_modele_ajoute_une_categorie_que_les_regles_ratent(monkeypatch):
    monkeypatch.setattr(module_detect, "_modele", FauxModele("sante"))
    texte = "Résume le dossier : le patient suit une chimiothérapie depuis mars."
    trouves = detect(texte, presidio=False, modele=True)
    assert [f["regle"] for f in trouves] == ["ml.sante"]
    assert trouves[0]["source"] == "modele"
    assert trouves[0]["action"] == "alerter"


def test_modele_ne_double_pas_une_categorie_deja_trouvee(monkeypatch):
    monkeypatch.setattr(module_detect, "_modele", FauxModele("finance"))
    assert [f["regle"] for f in detect(f"Notre IBAN : {IBAN}", presidio=False, modele=True)] == ["iban"]


def test_modele_sous_le_seuil_ne_signale_rien(monkeypatch):
    monkeypatch.setattr(module_detect, "_modele", FauxModele("sante", proba=0.55))
    assert detect("Le patient va mieux.", presidio=False, modele=True) == []


# ---------------------------------------------------------------- 7. Presidio (si installé)

def _presidio_installe() -> bool:
    try:
        import spacy
        import presidio_analyzer  # noqa: F401
        return spacy.util.is_package("fr_core_news_lg")
    except ImportError:
        return False


avec_presidio = pytest.mark.skipif(not _presidio_installe(),
                                   reason="presidio + spaCy fr_core_news_lg non installés")


@avec_presidio
def test_presidio_trouve_un_nom_de_personne(monkeypatch):
    monkeypatch.setenv("CYBERSENTINEL_PRESIDIO", "1")
    trouves = detect("Rédige un avertissement pour Kevin Bernard, il arrive en retard tous les jours.")
    noms = [f for f in trouves if f["regle"] == "presidio.personne"]
    assert noms and noms[0]["source"] == "presidio" and noms[0]["action"] == "alerter"


@avec_presidio
def test_presidio_ne_double_pas_les_regles(monkeypatch):
    monkeypatch.setenv("CYBERSENTINEL_PRESIDIO", "1")
    trouves = detect(f"Notre IBAN : {IBAN}")
    assert [f["regle"] for f in trouves] == ["iban"]
