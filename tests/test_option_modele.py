"""Tests de l'option du modèle ML dans detect() (carte S3 · 24, Nolan).

detect() doit marcher avec et sans le modèle :
  - option désactivée par défaut (variable CYBERSENTINEL_MODELE absente) ;
  - detect(texte, modele=True / False) force le choix pour un appel ;
  - option activée sans fichier modèle : règles seules, sans planter.

Les tests utilisent un faux modèle : ils passent sans scikit-learn ni
data/modele_baseline.joblib (c'est le cas dans la CI GitHub).
Lancement : python -m pytest tests/test_option_modele.py -v
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from detection import detect as module_detect  # noqa: E402
from detection.detect import action_finale, detect, mask_text  # noqa: E402

IBAN = "FR78 1009 6180 0409 4909 3295 718"
SANTE = "Rédige un mail à l'équipe : notre cariste est en arrêt jusqu'au 30/11 pour dépression."
CHAMPS = {"regle", "libelle", "categorie", "priorite", "score", "action", "motif",
          "debut", "fin", "extrait_masque", "source"}


class Probas(list):
    """Liste qui imite un tableau numpy (argmax), pour ne pas dépendre de numpy."""
    def argmax(self):
        return max(range(len(self)), key=self.__getitem__)


class FauxModele:
    """Imite le pipeline scikit-learn de data/baseline.py : 6 classes, une très probable."""
    classes_ = ["donnees_clients", "finance", "identite", "non_sensible", "sante", "secret_technique"]

    def __init__(self, categorie: str, score: float = 0.9):
        reste = (1 - score) / (len(self.classes_) - 1)
        self.probas = [score if c == categorie else reste for c in self.classes_]

    def predict_proba(self, textes):
        return [Probas(self.probas) for _ in textes]


@pytest.fixture
def faux_modele(monkeypatch):
    """Installe un faux modèle chargé ; renvoie une fonction pour en changer."""
    def installer(categorie="sante", score=0.9):
        monkeypatch.setattr(module_detect, "_modele", FauxModele(categorie, score))
        monkeypatch.setattr(module_detect, "_modele_charge", True)
    installer()
    return installer


def sources(texte, **options):
    return [f["source"] for f in detect(texte, presidio=False, **options)]


# ---------------------------------------------------------------- l'option

@pytest.mark.parametrize("valeur", ["1", "oui", "true", "ON"])
def test_valeurs_qui_activent(valeur):
    assert module_detect._option_activee(valeur)


@pytest.mark.parametrize("valeur", [None, "", "0", "non", "false"])
def test_valeurs_qui_desactivent(valeur):
    assert not module_detect._option_activee(valeur)


def test_desactive_par_defaut(faux_modele, monkeypatch):
    monkeypatch.setattr(module_detect, "UTILISER_MODELE", False)
    assert "modele" not in sources(SANTE)


def test_option_activee(faux_modele, monkeypatch):
    monkeypatch.setattr(module_detect, "UTILISER_MODELE", True)
    assert sources(SANTE) == ["modele"]


def test_appel_force_le_choix(faux_modele, monkeypatch):
    monkeypatch.setattr(module_detect, "UTILISER_MODELE", True)
    assert "modele" not in sources(SANTE, modele=False)
    monkeypatch.setattr(module_detect, "UTILISER_MODELE", False)
    assert sources(SANTE, modele=True) == ["modele"]


# ---------------------------------------------------------------- avec le modèle

def test_format_d_une_detection_du_modele(faux_modele):
    [f] = detect(SANTE, presidio=False, modele=True)
    assert set(f) == CHAMPS
    assert (f["regle"], f["categorie"], f["action"]) == ("ml.sante", "sante", "alerter")
    assert (f["debut"], f["fin"], f["extrait_masque"]) == (0, len(SANTE), "")


def test_sous_le_seuil_rien(faux_modele):
    faux_modele("sante", module_detect.SEUIL_MODELE - 0.01)
    assert sources(SANTE, modele=True) == []


def test_non_sensible_rien(faux_modele):
    faux_modele("non_sensible", 0.99)
    assert sources(SANTE, modele=True) == []


@pytest.mark.skipif(not module_detect.REGLES_DISPONIBLES, reason="rules/m1_detect.py absent")
def test_pas_de_doublon_avec_les_regles(faux_modele):
    faux_modele("finance", 0.95)
    trouves = detect(f"Merci de virer 1 200 € sur {IBAN}", presidio=False, modele=True)
    assert [f["source"] for f in trouves] == ["regle"]
    assert action_finale(trouves) == "bloquer"


def test_masquage_ignore_le_modele(faux_modele):
    trouves = detect(SANTE, presidio=False, modele=True)
    assert mask_text(SANTE, trouves) == SANTE


# ---------------------------------------------------------------- sans fichier modèle

def test_option_activee_sans_fichier(monkeypatch):
    """Pas de data/modele_baseline.joblib : detect() continue sans le modèle, sans planter."""
    monkeypatch.setattr(module_detect, "_modele", None)
    monkeypatch.setattr(module_detect, "_modele_charge", False)
    monkeypatch.setattr(module_detect, "CHEMIN_MODELE", RACINE / "existe_pas.joblib")
    texte = f"Merci de virer 1 200 € sur {IBAN}"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert detect(texte, presidio=False, modele=True) == detect(texte, presidio=False, modele=False)
        assert not module_detect.modele_disponible()


@pytest.mark.skipif(not module_detect.CHEMIN_MODELE.exists(),
                    reason="data/modele_baseline.joblib absent : python data/baseline.py pour le créer")
def test_vrai_modele():
    trouves = detect(SANTE, presidio=False, modele=True)
    assert all(set(f) == CHAMPS for f in trouves)
    assert action_finale(trouves) in (None, "alerter", "masquer", "bloquer")
