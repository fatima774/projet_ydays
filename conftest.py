"""Réglages pytest communs (carte S3 · 32, #106).

data/tests/test_presidio_fr.py importe Presidio dès le chargement : sur un PC
sans presidio + spaCy fr_core_news_lg, on l'ignore au lieu de faire échouer
tout `pytest`. La CI GitHub installe Presidio : là, il est toujours lancé.
"""


def _presidio_installe() -> bool:
    try:
        import presidio_analyzer  # noqa: F401
        import spacy
        return spacy.util.is_package("fr_core_news_lg")
    except ImportError:
        return False


collect_ignore = [] if _presidio_installe() else ["data/tests/test_presidio_fr.py"]
