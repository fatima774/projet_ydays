"""
Vérifie les scripts PowerShell du dépôt avant de les pousser :
Windows PowerShell 5.1 (celui de Windows) lit un .ps1 sans BOM en ANSI, et un BOM
en double casse le bloc de commentaires du début (erreur vue sur la VM le 02/12).

    python scripts/verifier_ps1.py
"""
import sys
from pathlib import Path

BOM = b"\xef\xbb\xbf"
echecs = 0
for fichier in sorted(Path(__file__).resolve().parent.parent.rglob("*.ps1")):
    octets = fichier.read_bytes()
    erreurs = []
    if not octets.startswith(BOM):
        erreurs.append("pas de BOM UTF-8 au début (PowerShell 5.1 lira les accents de travers)")
    elif octets[3:].startswith(BOM) or "﻿" in octets[3:].decode("utf-8", "replace"):
        erreurs.append("BOM en double ou au milieu du fichier")
    try:
        octets.decode("utf-8")
    except UnicodeDecodeError as e:
        erreurs.append(f"pas de l'UTF-8 valide ({e})")
    print(("ÉCHEC  " if erreurs else "OK     ") + str(fichier.name) + "".join(f"\n       {e}" for e in erreurs))
    echecs += bool(erreurs)
sys.exit(1 if echecs else 0)
