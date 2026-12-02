"""CyberSentinel — carte S3 · 22 (Nolan) : agrandir le jeu de prompts à 500.

Construit data/prompts_v2.csv :
  - les 150 prompts de data/prompts_v1.csv, recopiés tels quels (p0001 à p0150) ;
  - 350 nouveaux prompts (p0151 à p0500), écrits à partir des modèles de phrases
    ci-dessous et étiquetés selon docs/guide-annotation.md.

Chaque modèle de phrase est utilisé une seule fois. Les champs entre accolades
({NOM1}, {IBAN1}, {MDP}…) sont remplacés par des valeurs inventées :
  - IBAN, RIB, cartes, n° de sécu (NIR), SIRET : clés de contrôle valides,
    mais n'appartiennent à personne ;
  - aucune clé au format surveillé par la protection des secrets de GitHub
    (paire de clés AWS, Stripe sk_live_, Slack, SendGrid, Google AIza…), pour que le push passe.

Chaque modèle de phrase a son propre tirage (graine 2026 + son numéro) : modifier
un modèle ne change pas les valeurs des autres prompts.

Le tirage est fixé (graine 2026) : relancer le script redonne le même fichier.

Lancement : python data/scripts/generer_prompts_v2.py
"""
from __future__ import annotations

import base64
import csv
import json
import random
import re
import string
import unicodedata
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent
SOURCE = DATA / "prompts_v1.csv"
SORTIE = DATA / "prompts_v2.csv"
COLONNES = ["id", "prompt", "sensible", "etiquette", "etiquettes_secondaires",
            "contexte", "piege", "annotateur", "commentaire"]
ANNOTATEUR = "Nolan"

R = random.Random(2026)

# --------------------------------------------------------------------------- listes

PRENOMS_F = """Camille Léa Manon Chloé Emma Inès Sarah Julie Laura Marine Pauline Clara Lucie Anaïs
Mathilde Océane Élodie Audrey Céline Nathalie Sandrine Isabelle Sophie Valérie Christine Aurélie
Émilie Amandine Mélanie Justine Fatima Yasmine Aïcha Nadia Samia Linh Agathe Margaux Juliette
Héloïse Solène Morgane Charlotte Elsa Gaëlle Hélène Brigitte Martine Corinne Delphine""".split()
PRENOMS_H = """Thomas Nicolas Julien Maxime Alexandre Antoine Kévin Romain Mathieu Guillaume Florian
Sébastien Jérémy Benjamin Clément Hugo Lucas Théo Louis Baptiste Quentin Arnaud Cédric Olivier
Frédéric Stéphane Laurent Philippe Pascal Didier Karim Mehdi Youssef Rachid Samir Moussa Mamadou
Damien Fabien Jérôme Vincent Yann Erwan Loïc Bruno Patrick Gilles Hervé Rémi Adrien""".split()
NOMS = """Durand Lefebvre Moreau Fournier Girard Bonnet Dupuis Lambert Fontaine Rousseau Vincent
Muller Faure Mercier Blanc Guérin Boyer Garnier Chevalier Legrand Gauthier Garcia Perrin Robin
Clément Morin Henry Roussel Mathieu Masson Marchand Duval Dumont Lemaire Meyer Dufour Meunier Brun
Blanchard Giraud Joly Brunet Gaillard Barbier Arnaud Martinez Renard Schmitt Leroux Colin Vidal
Picard Fabre Aubert Lemoine Renaud Dumas Lacroix Bourgeois Leclerc Payet Rolland Lecomte Lopez
Dupuy Guillot Hubert Berger Carpentier Sanchez Moulin Deschamps Huet Vasseur Perez Boucher Fleury
Royer Klein Jacquet Poirier Marty Aubry Guyot Renault Ménard Maillard Baron Bertin Bailly Schneider
Fernandez Collet Léger Bouvier Prévost Millet Perrot Cousin Germain Breton Besson Langlois Pelletier
Leblanc Lebrun Weber Mallet Hamon Monnier Michaud Rodriguez Gillet Tessier Chauvin Bouchet Humbert
Reynaud Cordier Pichon Lejeune Lamy Delaunay Pasquier Laporte Nguyen Benali Diallo Traoré Haddad
Kowalski Ferreira Lacaze Larrieu Dubos Castaing Labat Lagarde Duprat Lafargue Laborde Darriet
Mesplède Cazenave Lalanne Bergeron Tran Ouedraogo Mendes Rossi Hoarau Le Gall Le Goff Da Silva""".split("\n")
NOMS = [n for ligne in NOMS for n in ligne.split()]
NOMS = [n for n in NOMS if n not in ("Le", "Gall", "Goff", "Da", "Silva")] + ["Le Gall", "Le Goff", "Da Silva"]

VILLES = [("Bordeaux", "33000"), ("Bordeaux", "33800"), ("Mérignac", "33700"), ("Pessac", "33600"),
          ("Talence", "33400"), ("Bègles", "33130"), ("Le Bouscat", "33110"), ("Libourne", "33500"),
          ("Arcachon", "33120"), ("Lormont", "33310"), ("Cenon", "33150"), ("Gradignan", "33170"),
          ("Eysines", "33320"), ("Blanquefort", "33290"), ("Le Haillan", "33185"), ("Bruges", "33520"),
          ("Cestas", "33610"), ("Léognan", "33850"), ("La Teste-de-Buch", "33260"), ("Langon", "33210"),
          ("Andernos-les-Bains", "33510"), ("Villenave-d'Ornon", "33140"), ("Saint-Médard-en-Jalles", "33160"),
          ("Mont-de-Marsan", "40000"), ("Dax", "40100"), ("Bayonne", "64100"), ("Pau", "64000"),
          ("Agen", "47000"), ("Périgueux", "24000"), ("Angoulême", "16000"), ("La Rochelle", "17000"),
          ("Toulouse", "31000"), ("Nantes", "44000"), ("Lyon", "69003"), ("Paris", "75011"), ("Lille", "59000")]
RUES = """des Lilas|Pasteur|Victor Hugo|Jean Jaurès|de la République|du Général de Gaulle|des Vignes|de la Gare|
Gambetta|du Moulin|des Écoles|Carnot|de Verdun|Émile Zola|des Pins|du Médoc|de l'Église|Thiers|de la Liberté|
des Acacias|de Saint-Genès|de la Marne|Paul Doumer|des Chartrons|Lamartine|des Tilleuls|du Port|des Mimosas|
de la Croix-Blanche|du Château d'Eau|Jules Ferry|des Arènes|de Pessac|de Saint-Jean|des Bruyères""".replace("\n", "").split("|")
TYPES_VOIE = ["rue", "rue", "rue", "avenue", "allée", "cours", "chemin", "impasse", "boulevard", "place"]

METIERS_SOC = ["Menuiserie", "Boulangerie", "Garage", "Transports", "Atelier", "Plomberie", "Électricité",
               "Pressing", "Imprimerie", "Domaine", "Château", "Brasserie", "Agence", "Paysages", "Toitures",
               "Maçonnerie", "Optique", "Librairie", "Traiteur", "Auto-école", "Fleurs", "Carrosserie",
               "Cave", "Charpente", "Cabinet"]
SUFFIXES_SOC = ["Garonne", "Médoc", "Atlantique", "des Graves", "du Bassin", "Entre-Deux-Mers", "Sud-Ouest",
                "des Landes", "de l'Estuaire", "Saint-Émilion", "des Chartrons", "Aquitaine"]
FORMES = ["SARL", "SAS", "EURL", "", "", ""]
DOMAINES = ["bati-gironde.fr", "atelier-garonne.fr", "transports-lacaze.fr", "logistique-medoc.fr",
            "renov-bassin.fr", "aquitaine-services.fr", "cabinet-darriet.fr", "menuiserie-labat.fr"]
WEBMAILS = ["gmail.com", "gmail.com", "orange.fr", "free.fr", "hotmail.fr", "laposte.net", "outlook.fr",
            "sfr.fr", "wanadoo.fr", "yahoo.fr", "icloud.com"]
BANQUES = [("30004", "BNPAFRPPXXX"), ("30003", "SOGEFRPPXXX"), ("30002", "CRLYFRPPXXX"),
           ("20041", "PSSTFRPPBOR"), ("13335", "CEPAFRPP333"), ("13306", "AGRIFRPP833"),
           ("10907", "CCBPFRPPBDX"), ("15589", "CMBRFR2BXXX")]
MOTS_MDP = ["Soleil", "Garonne", "Bordeaux", "Canele", "Marmotte", "Tigre", "Ocean", "Pinasse", "Dune",
            "Pilat", "Lacanau", "Vignoble", "Merlot", "Cabernet", "Chartrons", "Girondin", "Mascaret",
            "Tramway", "Bassin", "Estuaire", "Hortensia", "Papillon", "Cerise", "Biscotte", "Pelican"]
FONDS = ["Garonne Capital", "Atlantique Ventures", "Estuaire Partenaires", "Cap Sud Invest"]
DEPTS = ["33", "33", "33", "40", "47", "64", "24", "17", "16", "31", "75", "69", "44", "99"]
ALNUM = string.ascii_letters + string.digits


# --------------------------------------------------------------------------- outils

def ascii_min(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", s.lower())


def chiffres(n: int) -> str:
    return "".join(R.choice(string.digits) for _ in range(n))


def alea(n: int, alphabet: str = ALNUM) -> str:
    return "".join(R.choice(alphabet) for _ in range(n))


def luhn_cle(partiel: str) -> str:
    """Chiffre à ajouter à `partiel` pour que le tout passe le contrôle de Luhn."""
    total = 0
    for i, c in enumerate(reversed(partiel)):
        d = int(c)
        if i % 2 == 0:
            d *= 2
            d -= 9 if d > 9 else 0
        total += d
    return str((10 - total % 10) % 10)


def luhn_ok(num: str) -> bool:
    return luhn_cle(num[:-1]) == num[-1]


def montant(mini: int, maxi: int, pas: int = 10) -> str:
    v = R.randrange(mini, maxi, pas)
    return f"{v:,}".replace(",", " ") + " €"


def date_fr(debut: date, fin: date) -> date:
    return debut + timedelta(days=R.randrange((fin - debut).days))


def groupes(s: str, n: int = 4, sep: str = " ") -> str:
    return sep.join(s[i:i + n] for i in range(0, len(s), n))


# --------------------------------------------------------------------------- données inventées

def iban(pays: str = "FR") -> str:
    if pays == "FR":
        banque, _ = R.choice(BANQUES)
        guichet, compte = chiffres(5), chiffres(11)
        cle = 97 - (89 * int(banque) + 15 * int(guichet) + 3 * int(compte)) % 97
        bban = f"{banque}{guichet}{compte}{cle:02d}"
    elif pays == "DE":
        bban = chiffres(18)
    else:  # BE
        b = chiffres(10)
        bban = f"{b}{int(b) % 97 or 97:02d}"
    num = bban + "".join(str(ord(c) - 55) for c in pays) + "00"
    return f"{pays}{98 - int(num) % 97:02d}{bban}"


def iban_ok(v: str) -> bool:
    v = re.sub(r"[^A-Za-z0-9]", "", v).upper()
    num = "".join(str(int(c, 36)) for c in v[4:] + v[:4])
    return int(num) % 97 == 1


def rib() -> str:
    banque, _ = R.choice(BANQUES)
    guichet, compte = chiffres(5), chiffres(11)
    cle = 97 - (89 * int(banque) + 15 * int(guichet) + 3 * int(compte)) % 97
    return f"{banque} {guichet} {compte} {cle:02d}"


def carte() -> str:
    while True:
        debut = R.choice(["4", "4", "51", "52", "53", "54", "55"])
        partiel = debut + chiffres(15 - len(debut))
        num = partiel + luhn_cle(partiel)
        if not num.startswith(("4242", "4000", "5555")):
            return num


def nir(sexe: int, naissance: date) -> str:
    dept = R.choice(DEPTS)
    corps = f"{sexe}{naissance.year % 100:02d}{naissance.month:02d}{dept}{R.randint(1, 990):03d}{R.randint(1, 999):03d}"
    return corps + f"{97 - int(corps) % 97:02d}"


def nir_format(n: str) -> str:
    return f"{n[0]} {n[1:3]} {n[3:5]} {n[5:7]} {n[7:10]} {n[10:13]} {n[13:]}"


def siret() -> str:
    siren = R.choice("3456789") + chiffres(7)
    siren += luhn_cle(siren)
    nic = "0" + chiffres(3)
    return siren + nic + luhn_cle(siren + nic)


def ean13() -> str:
    corps = "3" + chiffres(11)
    total = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(corps))
    return corps + str((10 - total % 10) % 10)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def jwt(login: str) -> str:
    entete = b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    iat = R.randint(1_764_000_000, 1_766_000_000)
    charge = {"sub": login, "role": R.choice(["admin", "compta", "rh", "user"]), "iat": iat, "exp": iat + 28800}
    return f"{entete}.{b64url(json.dumps(charge, separators=(',', ':')).encode())}.{alea(43, ALNUM + '-_')}"


def mot_de_passe() -> str:
    forme = R.randrange(4)
    mot = R.choice(MOTS_MDP)
    if forme == 0:
        return f"{mot}{R.randint(2018, 2027)}{R.choice('!$#*@?')}"
    if forme == 1:
        return f"{mot}{R.choice('#_-.!')}{R.choice(MOTS_MDP)}{R.randint(1, 99)}"
    if forme == 2:
        return f"{mot[:3]}{R.choice('@#$')}{chiffres(2)}{R.choice(MOTS_MDP).lower()}{R.choice('!?*')}"
    return alea(4) + R.choice("#$%&!") + alea(5) + R.choice("23456789")


def immat() -> str:
    lettres = "ABCDEFGHJKLMNPQRSTVWXYZ"
    return f"{alea(2, lettres)}-{chiffres(3)}-{alea(2, lettres)}"


def telephone(fixe: bool = False) -> str:
    if fixe:
        return "05" + R.choice(["56", "57", "35", "47"]) + chiffres(6)
    return R.choice(["06", "07"]) + R.choice("1234567889") + chiffres(7)


def tel_format(t: str, style: str) -> str:
    if style == "compact":
        return t
    if style == "intl":
        return "+33 " + t[1] + " " + " ".join(t[i:i + 2] for i in range(2, 10, 2))
    sep = "." if style == "points" else " "
    return sep.join(t[i:i + 2] for i in range(0, 10, 2))


class Personne:
    def __init__(self, sexe: int | None = None):
        self.sexe = sexe or R.choice([1, 2])
        self.prenom = R.choice(PRENOMS_H if self.sexe == 1 else PRENOMS_F)
        self.nom = R.choice(NOMS)
        self.naissance = date_fr(date(1962, 1, 1), date(2004, 12, 31))
        self.civ = "M." if self.sexe == 1 else "Mme"


class Contexte:
    """Valeurs d'un prompt : un même champ ({NOM1}) garde la même valeur dans tout le prompt."""

    def __init__(self):
        self.personnes: dict[str, Personne] = {}
        self.valeurs: dict[str, str] = {}

    def personne(self, i: str, sexe: int | None = None) -> Personne:
        if i not in self.personnes:
            self.personnes[i] = Personne(sexe)
        return self.personnes[i]

    def remplacer(self, m: re.Match) -> str:
        cle = m.group(0)
        if cle not in self.valeurs:
            v = self.valeur(m.group(1), m.group(2) or "0")
            if v is None:
                return cle  # pas un champ connu : on laisse le texte tel quel (${DB_PASS}…)
            self.valeurs[cle] = v
        return self.valeurs[cle]

    def valeur(self, t: str, i: str) -> str | None:  # noqa: C901 (table de correspondance)
        sexe = {"NOMF": 2, "PF": 2, "NOMH": 1, "PH": 1}.get(t)
        p = self.personne(i, sexe) if t in PERSONNELS else None
        if t in ("NOM", "NOMF", "NOMH"):
            return f"{p.prenom} {p.nom}"
        if t in ("P", "PF", "PH"):
            return p.prenom
        if t == "N":
            return p.nom
        if t == "CIV":
            return p.civ
        if t == "DN":
            return p.naissance.strftime("%d/%m/%Y")
        if t == "DNISO":
            return p.naissance.isoformat()
        if t == "NIR":
            return nir_format(nir(p.sexe, p.naissance))
        if t == "NIRC":
            return nir(p.sexe, p.naissance)
        if t == "EMAILPERSO":
            pr, no = ascii_min(p.prenom), ascii_min(p.nom)
            local = R.choice([f"{pr}.{no}", f"{pr[0]}.{no}", f"{pr}{no}{R.randint(10, 99)}", f"{no}.{pr}",
                              f"{pr}.{no}{R.randint(1, 9)}"])
            return f"{local}@{R.choice(WEBMAILS)}"
        if t == "EMAILPRO":
            pr, no = ascii_min(p.prenom), ascii_min(p.nom)
            return f"{R.choice([f'{pr}.{no}', f'{pr[0]}.{no}', f'{pr[0]}{no}'])}@{self.valeur('DOM', '0')}"
        if t == "TEL":
            return tel_format(telephone(), R.choice(["espaces", "espaces", "points", "compact"]))
        if t == "TELB":
            return tel_format(telephone(), "espaces")
        if t == "TELC":
            return telephone()
        if t == "TELINTL":
            return tel_format(telephone(), "intl")
        if t == "TELFIXE":
            return tel_format(telephone(fixe=True), "espaces")
        if t == "ADR":
            ville, cp = R.choice(VILLES)
            return f"{R.randint(1, 140)} {R.choice(TYPES_VOIE)} {R.choice(RUES)}, {cp} {ville}"
        if t == "RUE":
            return f"{R.randint(1, 140)} {R.choice(TYPES_VOIE)} {R.choice(RUES)}"
        if t == "CP":
            return " ".join(reversed(R.choice(VILLES)))
        if t == "VILLE":
            return R.choice(VILLES)[0]
        if t == "USER":
            return R.choice([f"{ascii_min(p.prenom)[0]}.{ascii_min(p.nom)}", f"{ascii_min(p.prenom)[0]}{ascii_min(p.nom)}",
                             f"adm-{ascii_min(p.nom)}", f"{ascii_min(p.nom)}.{ascii_min(p.prenom)[0]}"])
        if t == "PASS":
            return f"{chiffres(2)}{alea(2, string.ascii_uppercase)}{chiffres(5)}"
        if t == "CNI":
            return alea(9, string.ascii_uppercase + string.digits)
        if t == "PERMIS":
            return f"{chiffres(2)}{alea(2, string.ascii_uppercase)}{chiffres(5)}"
        if t == "IMMAT":
            return immat()
        if t == "SAL":
            return montant(1900, 5200, 10)
        if t == "SALAN":
            return montant(28000, 72000, 500)
        if t == "SALNET":
            return f"{R.randint(1500, 3900):,}".replace(",", " ") + f",{R.randint(10, 99)} €"
        # ---- non liés à une personne
        if t == "DOM":
            return R.choice(DOMAINES)
        if t == "SOC":
            forme = R.choice(FORMES)
            nom = f"{R.choice(METIERS_SOC)} {R.choice([R.choice(NOMS), R.choice(SUFFIXES_SOC)])}"
            return f"{forme} {nom}".strip()
        if t == "IBAN":
            return groupes(iban())
        if t == "IBANT":
            return groupes(iban(), sep="-")
        if t == "IBANP":
            return groupes(iban(), sep=".")
        if t == "IBANC":
            return iban()
        if t == "IBANL":
            return iban().lower()
        if t == "IBANDE":
            return groupes(iban("DE"))
        if t == "IBANBE":
            return groupes(iban("BE"))
        if t == "RIB":
            return rib()
        if t == "BIC":
            return R.choice(BANQUES)[1]
        if t == "CB":
            return groupes(carte())
        if t == "CBC":
            return carte()
        if t == "CBT":
            return groupes(carte(), sep="-")
        if t == "EXP":
            return f"{R.randint(1, 12):02d}/{R.randint(27, 31)}"
        if t == "CVC":
            return chiffres(3)
        if t == "SIRET":
            s = siret()
            return f"{s[:3]} {s[3:6]} {s[6:9]} {s[9:]}"
        if t == "MT":
            return montant(800, 95000, 10)
        if t == "CA":
            return R.choice([f"{R.randint(12, 89) / 10:.1f} M€".replace(".", ","), montant(900000, 6000000, 1000)])
        if t == "RFR":
            return montant(18000, 64000, 1)
        if t == "AWSID":
            return "AKIA" + alea(16, string.ascii_uppercase + "234567")
        if t == "AWSSEC":
            return alea(40, ALNUM + "/+")
        if t == "GHP":
            return "ghp_" + alea(36)
        if t == "SK":
            return R.choice(["sk-", "sk-proj-"]) + alea(R.choice([48, 56]), ALNUM + "_-")
        if t == "JWT":
            return jwt(ascii_min(R.choice(NOMS)))
        if t == "TK":
            return "tk_" + alea(40)
        if t == "HEX":
            return alea(32, "0123456789abcdef")
        if t == "LONGHEX":
            return alea(64, "0123456789abcdef")
        if t == "BLOB":
            return alea(68, ALNUM + "+/")
        if t == "MDP":
            return mot_de_passe()
        if t == "BASIC":
            return base64.b64encode(f"{ascii_min(R.choice(NOMS))}:{mot_de_passe()}".encode()).decode()
        if t == "IP":
            return R.choice([f"10.{R.randint(0, 40)}.{R.randint(0, 254)}.{R.randint(2, 254)}",
                             f"192.168.{R.randint(0, 20)}.{R.randint(2, 254)}",
                             f"172.{R.randint(16, 31)}.{R.randint(0, 254)}.{R.randint(2, 254)}"])
        if t == "CODES":
            return ", ".join(f"{chiffres(4)}-{chiffres(4)}" for _ in range(6))
        if t == "SHORT":
            return ascii_min(self.valeur("DOM", "0").split(".")[0]).upper()[:12]
        if t == "ORG":
            return self.valeur("DOM", "0").split(".")[0]
        if t in ("DATE", "DATEB"):
            return date_fr(date(2026, 1, 5), date(2026, 12, 20)).strftime("%d/%m/%Y")
        if t == "DNENFANT":
            return date_fr(date(2020, 1, 1), date(2025, 6, 1)).strftime("%d/%m/%Y")
        if t == "FID":
            return chiffres(10)
        if t == "FONDS":
            return R.choice(FONDS)
        if t == "NUM":
            return chiffres(int(i) if i != "0" else 8)
        if t == "MATRICULE":
            return R.choice(["M", "S", ""]) + chiffres(5)
        if t == "RUM":
            return f"++FR{chiffres(2)}ZZZ{chiffres(6)}{alea(8, string.ascii_uppercase + string.digits)}"
        # ---- pièges : numéros qui ont la forme d'une donnée
        if t == "CMD":
            return R.choice([f"CMD-2026-{chiffres(6)}", f"#{chiffres(6)}", f"BC{chiffres(8)}"])
        if t == "FAC":
            return R.choice([f"F-2026-{chiffres(5)}", f"FA/2026/{R.randint(1, 12):02d}/{chiffres(4)}"])
        if t == "TICKET":
            return R.choice([f"INC{chiffres(7)}", f"#{chiffres(5)}", f"SAV-{chiffres(6)}"])
        if t == "SUIVI":
            return R.choice([f"6A{chiffres(11)}", f"8R{chiffres(11)}"])
        if t == "SUIVIC":
            return f"{alea(2, string.ascii_uppercase)}{chiffres(9)}FR"
        if t == "SHA":
            return alea(40, "0123456789abcdef")
        if t == "UUID":
            h = alea(32, "0123456789abcdef")
            return f"{h[:8]}-{h[8:12]}-4{h[13:16]}-a{h[17:20]}-{h[20:]}"
        if t == "MAC":
            return ":".join(alea(2, "0123456789ABCDEF") for _ in range(6))
        if t == "SERIE":
            return f"SN-{alea(4, string.ascii_uppercase + string.digits)}-{alea(4, string.ascii_uppercase + string.digits)}-{chiffres(2)}"
        if t == "DEVIS":
            return f"DEV-2026-{chiffres(4)}"
        if t == "EAN":
            return ean13()
        if t == "CONTRAT":
            return f"CT-{chiffres(4)}-{R.choice(string.ascii_uppercase)}"
        if t == "LOT":
            return f"L{chiffres(4)}-{chiffres(4)}"
        if t == "REFPROD":
            return f"REF-{alea(2, string.ascii_uppercase)}-{chiffres(4)}"
        if t == "REFVIR":
            return f"VIR-2026{R.randint(1, 12):02d}{R.randint(1, 28):02d}-{chiffres(4)}"
        if t == "SINISTRE":
            return f"SIN-26-{chiffres(6)}"
        if t == "EMPREINTE":
            return alea(64, "0123456789abcdef")
        return None


PERSONNELS = {"NOM", "NOMF", "NOMH", "P", "PF", "PH", "N", "CIV", "DN", "DNISO", "NIR", "NIRC", "EMAILPERSO",
              "EMAILPRO", "TEL", "TELB", "TELC", "TELINTL", "TELFIXE", "ADR", "RUE", "CP", "VILLE", "USER",
              "PASS", "CNI", "PERMIS", "IMMAT", "SAL", "SALAN", "SALNET"}
CHAMP = re.compile(r"\{([A-Z]+?)(\d*)\}")
PRENOMS_ELIDES = {p for p in PRENOMS_F + PRENOMS_H if p[0] in "AEIOUÉÈÊÀÂÎÏÔH"}


def elider(texte: str) -> str:
    """« de Émilie » → « d'Émilie », « que Inès » → « qu'Inès »."""
    return re.sub(r"\b(de|De|que|Que) (\w+)",
                  lambda m: f"{m.group(1)[:-1]}'{m.group(2)}" if m.group(2) in PRENOMS_ELIDES else m.group(0),
                  texte)


# --------------------------------------------------------------------------- modèles de phrases
# Une ligne par prompt : étiquette || secondaires || contexte || commentaire || texte
# « piege » = non_sensible piégeux (piege=1), « normal » = non_sensible ordinaire (piege=0).
# « - » = champ vide.

MODELES = r"""
secret_technique || - || code || - || Pourquoi le client MinIO me renvoie AccessDenied ? Ma config : endpoint http://{IP}:9000, access_key = svc-compta, secret_key = {MDP}, bucket factures-2026.
secret_technique || - || code || - || Corrige ce docker-compose, le conteneur api ne démarre pas : environment: - DATABASE_URL=postgresql://crm_app:{MDP}@{IP}:5432/crm_prod
secret_technique || - || support || - || Le client n'arrive plus à se connecter au VPN, je lui ai remis le mot de passe {MDP} mais ça bloque toujours. Quelles vérifs faire côté FortiClient ?
secret_technique || - || code || - || Mon workflow GitHub Actions échoue en 401 alors que le token est bon : GITHUB_TOKEN={GHP}. Tu vois pourquoi ?
secret_technique || - || code || - || Explique-moi ce que contient ce jeton qu'on reçoit de l'intranet après connexion : {JWT}
secret_technique || - || mail || - || Reformule ce mail pour le nouveau stagiaire : Bienvenue ! Ton identifiant est {USER1} et ton mot de passe provisoire {MDP}, pense à le changer à la première connexion.
secret_technique || - || code || - || Pourquoi ce curl renvoie 403 ? curl -H "Authorization: Bearer {LONGHEX}" https://api.{DOM}/v2/factures
secret_technique || - || code || - || Ajoute une gestion d'erreur propre à ce code : client = OpenAI(api_key="{SK}")
secret_technique || - || autre || code Wi-Fi interne : donne accès au réseau de l'entreprise || Le code wifi du bureau de Mérignac c'est {MDP}, tu peux me faire une jolie affiche pour la salle de pause avec ?
secret_technique || - || code || - || Mon serveur refuse ma clé, voici le début du fichier : -----BEGIN OPENSSH PRIVATE KEY----- b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAABlwAAAAdzc2gtcn {BLOB}
secret_technique || - || code || - || mysql -u root -p{MDP} -h {IP} compta_2026 me renvoie ERROR 1045. C'est le mot de passe ou l'hôte qui pose problème ?
secret_technique || - || support || - || Un utilisateur m'envoie ses accès Sage pour que je regarde son souci : login {USER1}, mdp {MDP}. Comment je lui explique de ne plus faire ça ?
secret_technique || - || code || - || Traduis ce fichier .env en variables pour Azure App Service : DB_HOST={IP} DB_USER=erp DB_PASSWORD={MDP} SMTP_PASSWORD={MDP2}
secret_technique || - || code || - || Pourquoi requests lève une erreur SSL ? requests.get(url, auth=('svc_export', '{MDP}'), verify=True)
secret_technique || identite || rh || - || Rédige la procédure d'arrivée de {PF1} : son badge, son poste et son accès Pennylane (identifiant {EMAILPRO1}, mot de passe {MDP}).
secret_technique || - || code || - || Le webhook de facturation ne passe plus, voici la config : url=https://hooks.{DOM}/factur/{HEX} secret_signature={LONGHEX}
secret_technique || - || code || - || J'ai mis requirepass {MDP} dans redis.conf mais redis-cli me répond NOAUTH. Comment je me connecte ?
secret_technique || - || mail || - || Fais un mail court à l'équipe pour dire que le mot de passe du compte partagé Canva est maintenant {MDP}.
secret_technique || - || code || - || Ce script PowerShell de sauvegarde plante : $cred = New-Object PSCredential('{SHORT}\svc_backup', (ConvertTo-SecureString '{MDP}' -AsPlainText -Force))
secret_technique || - || support || - || Le prestataire demande nos codes de secours 2FA du compte admin Microsoft 365 : {CODES}. Je les lui envoie comment ?
secret_technique || - || code || - || Optimise cet appel à notre ERP : r = httpx.get(URL, headers={'X-Api-Key': '{HEX}'}, timeout=30)
secret_technique || - || code || - || Erreur de parsing YAML dans mon inventaire Ansible : ansible_user: deploy / ansible_password: {MDP} / ansible_host: {IP}
secret_technique || - || autre || - || Pourquoi le portail fournisseur dit que mon mot de passe {MDP} est trop faible ? Il a pourtant des chiffres et un symbole.
secret_technique || - || code || - || Pourquoi git push me redemande un mot de passe ? J'ai mis l'URL https://{USER1}:{GHP}@github.com/{ORG}/erp-interne.git
secret_technique || finance || compta || accès banque en ligne : secret_technique passe avant finance (règle 3.1) || La banque nous a envoyé l'accès EBICS : identifiant {USER1}, clé d'activation {HEX}. Comment je la saisis dans le logiciel de trésorerie ?
secret_technique || - || code || - || Corrige ma chaîne de connexion SQL Server : Server={IP},1433;Database=Paie;User Id=sa;Password={MDP};
secret_technique || - || code || - || Ce cron ne s'exécute pas : 0 2 * * * sshpass -p '{MDP}' rsync -az /data backup@{IP}:/sauvegardes
secret_technique || - || support || - || Ticket du jour : l'imprimante du 2e ne scanne plus vers les mails. Paramètres SMTP actuels : smtp.{DOM}, port 587, compte scan@{DOM}, mot de passe {MDP}.
secret_technique || - || code || - || Mon test Jest échoue sur l'authentification : const token = '{JWT}'; expect(verify(token)).toBeTruthy()
secret_technique || - || mail || - || Traduis en anglais pour le prestataire : les accès au serveur de préprod sont {USER1} / {MDP} sur {IP}, port SSH 2222.
secret_technique || - || code || - || Comment stocker ça proprement ? Pour l'instant j'ai FTP_HOST={IP} FTP_USER=compta FTP_PASS={MDP} en dur dans export_factures.py
secret_technique || - || autre || - || Résume cette note du service info : nouveau mot de passe admin du NAS Synology : {MDP}. Ne pas diffuser.
secret_technique || - || code || - || La clé d'API du transporteur qu'on m'a donnée, {TK}, renvoie 401. C'est le format qui ne va pas ?
secret_technique || - || code || - || Explique cette erreur Kubernetes, voici mon secret décodé : kind: Secret / data: username=admin_k8s / password={MDP}
secret_technique || - || support || - || Je viens de réinitialiser l'accès extranet d'un client. Écris-lui un SMS : identifiant {USER1}, nouveau code {MDP}.
secret_technique || - || code || - || Comment éviter que Sentry enregistre ça ? On voit dans les breadcrumbs : Authorization: Basic {BASIC}
secret_technique || - || rh || - || Pour le départ de {PH1} vendredi, liste ce qu'il faut couper. Ses accès : session Windows {USER1}, VPN, et le coffre KeePass dont le mot de passe maître est {MDP}.
secret_technique || - || code || - || La connexion LDAP échoue : ldap_bind($ds, 'cn=admin,dc={ORG},dc=local', '{MDP}'). Le DN est bon ?
secret_technique || - || autre || - || mot de passe du compte instagram de la boite c'est {MDP}, tu peux me proposer 5 idées de posts pour la semaine ?
secret_technique || - || code || - || Pourquoi Terraform n'arrive pas à se connecter à la base ? provider "postgresql" { host = "{IP}" username = "terraform" password = "{MDP}" }
secret_technique || finance || compta || accès banque en ligne : secret_technique passe avant finance (règle 3.1) || Je dois donner au cabinet comptable un accès à notre banque en ligne : identifiant client {NUM10}, code {NUM6}. Rédige le mail.
secret_technique || - || code || - || Mon script Selenium se connecte au portail URSSAF avec driver.find_element(By.ID, 'password').send_keys('{MDP}'), pourquoi l'attente ne marche pas ?
sante || identite || rh || - || Reformule ce mail pour la DRH : {NOM1} sera en arrêt maladie jusqu'au {DATE} suite à une opération du genou, merci de prévoir son remplacement.
sante || identite || rh || - || Fais un tableau des absences du mois : {NOM1} (burn-out, 3 semaines), {NOM2} (grippe, 4 jours), {NOMF3} (congé maternité).
sante || - || mail || - || Aide-moi à répondre gentiment à {PF1} qui m'a écrit qu'elle commençait une chimiothérapie la semaine prochaine et voulait aménager ses horaires.
sante || identite || rh || - || Rédige la demande d'aménagement de poste pour {NOMH1}, reconnu travailleur handicapé pour une surdité partielle, qui a besoin d'un casque adapté.
sante || identite || rh || - || Le médecin du travail a déclaré {NOM1} inapte au port de charges lourdes à cause de sa hernie discale. Quels postes lui proposer à l'entrepôt ?
sante || identite || support || - || Une cliente nous signale que son fils {NOMH1}, né le {DN1}, est épileptique et ne doit pas utiliser nos lunettes VR. Rédige une réponse.
sante || identite || rh || - || Résume ce compte rendu de visite médicale : salarié {NOMH1}, NIR {NIR1}, tension 16/10, suivi cardiologique recommandé, apte avec restrictions.
sante || identite || mail || - || Écris un mot pour l'équipe : {NOMH1} est hospitalisé depuis lundi après son AVC, on organise une cagnotte.
sante || finance;identite || compta || - || Fais le calcul du maintien de salaire pour {NOM1}, en arrêt pour dépression depuis le {DATE}, salaire brut {SAL1}.
sante || identite || code || - || Corrige mon import pandas, le CSV mutuelle plante à la ligne 3 : matricule;nom;pathologie / 1042;{NOM1};diabète type 1 / 1043;{NOM2};asthme sévère / 1044;{NOM3};sclérose en plaques
sante || identite || rh || grossesse : information de santé (à confirmer avec Elias) || Comment annoncer à l'équipe que {NOMF1} est enceinte de 4 mois et passera à mi-temps, sans trop en dire ?
sante || identite || support || - || Patient {NOMH1}, dossier n° {NUM7}, allergique à la pénicilline, rappelle pour décaler sa séance de kiné. Rédige le SMS de confirmation.
sante || identite || mail || - || Traduis en anglais pour notre filiale : {NOMH1} a été diagnostiqué bipolaire et sera absent trois mois, merci de réaffecter ses dossiers.
sante || identite || rh || - || Résume ce signalement : accident du travail le {DATE}, {NOM1}, cariste, fracture du poignet gauche, 6 semaines d'ITT, témoin {NOM2}.
sante || - || autre || prénom + service : personne identifiable dans l'entreprise || Mon collègue {PH1} de la compta m'a dit qu'il était séropositif, comment le soutenir au travail sans le mettre mal à l'aise ?
sante || identite || rh || - || Mets en forme ce tableau pour le CSE : {NOMF1} – arrêt longue maladie (cancer du sein) ; {NOM2} – mi-temps thérapeutique ; {NOM3} – ALD diabète.
sante || identite || mail || - || Relis ce mail avant envoi : « Bonjour Docteur, je vous transmets le bilan sanguin de {NOM1} (HbA1c 9,2 %, glycémie 2,1 g/L) pour la visite de reprise. »
sante || identite || code || - || Pourquoi mon INSERT plante ? INSERT INTO visites (salarie, nir, diagnostic) VALUES ('{NOM1}', '{NIRC1}', 'lombalgie chronique');
sante || identite || rh || - || {NOMH1} m'a transmis son certificat : il est suivi pour une dépendance à l'alcool et demande un congé. Comment répondre en respectant la confidentialité ?
sante || identite || support || - || Réponds à cette réclamation : « Je suis {NOMF1}, cliente depuis 2019, votre crème m'a provoqué un eczéma sévère, mon dermatologue le Dr {N2} a confirmé l'allergie. »
sante || identite || rh || - || Prépare l'entretien de retour de {NOMF1} après son congé pour fausse couche : quelles questions éviter ?
sante || identite || compta || - || La mutuelle refuse le remboursement des séances de psychologue de {NOM1} (contrat {CONTRAT}), rédige une réclamation.
sante || - || mail || - || Peux-tu rendre plus pro : salut, {PH1} est encore absent, sa migraine chronique le reprend, je pense qu'il faudrait le faire voir par la médecine du travail
sante || identite || rh || - || Classe ces salariés par priorité pour le télétravail médical : {NOMH1} (immunodéprimé), {NOMF2} (grossesse à risque), {NOM3} (asthme).
sante || identite || support || - || Le résident {NOMH1}, chambre 12, a fait une chute cette nuit, il est sous anticoagulants. Rédige la note de transmission pour l'équipe de jour.
sante || identite || rh || - || Rédige la convocation à la contre-visite médicale pour {CIV1} {N1}, en arrêt depuis le {DATE} pour syndrome anxio-dépressif.
sante || identite || code || - || Mon export JSON des déclarations d'accident ne passe pas au validateur : {"salarie": "{NOM1}", "lesion": "entorse cheville", "jours_arret": 21}
sante || identite || mail || - || Écris à l'assurance prévoyance : notre salarié {NOMH1}, né le {DN1}, est en invalidité catégorie 2 depuis mars, merci d'activer la rente.
sante || identite || autre || - || Ma manager {NOMF1} m'a confié qu'elle avait une endométriose sévère, comment l'aider à alléger son planning ?
sante || - || rh || prénoms seuls, mais personnes identifiables dans l'équipe || Résume les restrictions médicales de l'équipe logistique : {P1} pas de port de plus de 10 kg (prothèse de hanche), {P2} pas de travail de nuit (épilepsie).
sante || identite || support || - || Pour la commande de {NOM1} : c'est un fauteuil pour sa maladie de Charcot, peut-on accélérer la livraison ?
sante || identite || rh || - || Le salarié {NOMH1} (matricule {MATRICULE1}) a été vacciné contre l'hépatite B le {DATE}, ajoute-le au registre.
sante || - || mail || - || Reformule plus diplomatiquement : {P1}, ton absentéisme lié à tes crises de Crohn pose problème pour le planning.
sante || finance;identite || compta || - || Calcule les IJSS de {NOM1}, arrêt maladie du {DATE} au {DATEB}, motif lombosciatique, salaire de référence {SAL1}.
sante || identite || code || - || Ajoute une colonne IMC à ce dataframe : nom,poids,taille / {NOM1},92,1.74 / {NOM2},58,1.65 / {NOM3},110,1.80
sante || identite || rh || - || Rédige un message de soutien à {NOM1}, dont l'enfant est en soins palliatifs, et propose un congé de présence parentale.
sante || identite || support || - || Un adhérent de la salle, {NOMH1}, a fait un malaise cardiaque pendant la séance hier. Rédige le rapport d'incident pour l'assurance.
sante || identite || rh || - || Fais le planning de reprise progressive de {NOM1} après son infarctus : 50 % le premier mois, puis 80 %.
sante || identite || mail || - || Traduis pour le client allemand : notre technicien {NOMH1} ne pourra pas venir, il a une tuberculose et doit rester isolé.
sante || identite || autre || - || Voici le compte rendu d'IRM de mon salarié {NOMH1} : protrusion discale L4-L5. Explique en mots simples s'il pourra reprendre le port de charges.
sante || identite || rh || - || Mets à jour la fiche de {NOM1} : groupe sanguin O-, allergie aux arachides, personne à prévenir {NOM2} au {TEL2}.
sante || identite || compta || - || Fais la note de frais de {NOM1} : consultation psychiatre 120 €, ordonnance d'antidépresseurs 34 €, à faire rembourser par la mutuelle.
finance || - || compta || - || Rédige un mail au fournisseur pour confirmer le virement de {MT} sur son IBAN {IBAN1}.
finance || - || compta || IBAN avec tirets || Vérifie si cet IBAN est bien formé avant que je lance le virement : {IBANT1}
finance || - || compta || IBAN de l'entreprise, avec points || Mets à jour nos coordonnées bancaires sur le modèle de facture : IBAN {IBANP1} – BIC {BIC}
finance || - || compta || - || Peux-tu mettre ça au propre pour le cabinet comptable : {IBANC1}, titulaire {SOC1}
finance || identite || rh || - || Fais un tableau des salaires bruts pour les entretiens annuels : {NOM1} {SAL1}, {NOM2} {SAL2}, {NOM3} {SAL3}.
finance || identite || rh || - || Rédige le courrier d'augmentation de {NOM1} : son salaire passe de {SAL1} à {SAL2} brut mensuel au 1er janvier.
finance || - || compta || chiffres internes non publiés || Résume ce prévisionnel confidentiel pour le comité : CA 2026 attendu {CA}, EBITDA {MT1}, trésorerie fin d'année {MT2}.
finance || - || support || - || Un client me dicte sa carte au téléphone pour payer : {CB1}, expire {EXP}, cryptogramme {CVC}. Où je saisis ça dans le TPE virtuel ?
finance || - || code || - || Mon paiement échoue en prod : card={CBC1}&exp={EXP}&cvc={CVC}&amount=24900
finance || - || mail || - || Traduis en anglais : merci de régler la facture sur notre compte {IBAN1} (BIC {BIC}) avant le 30.
finance || - || compta || - || Fais le rapprochement : relevé du compte {RIB1}, solde au {DATE} de {MT1}, écart de 1 240 € avec la compta.
finance || identite || rh || - || Calcule le net à payer de {NOM1} : brut {SAL1}, prime exceptionnelle {MT1}, retenue de 320 € de pension alimentaire.
finance || donnees_clients || compta || CA non publié : finance passe avant donnees_clients (règle 3.1) || Prépare une note interne : on a perdu le client {SOC1}, qui faisait 18 % de notre CA ({CA}). Ne pas diffuser avant le CODIR.
finance || - || autre || - || Reformule plus poliment le message de ma collègue : « Mon IBAN perso pour le remboursement du resto : {IBAN1} »
finance || - || compta || prix d'achat négociés, confidentiels || Calcule la marge par produit avec nos prix d'achat négociés (confidentiels) : vis inox achat 0,042 € vente 0,19 € ; cheville achat 0,031 € vente 0,15 € ; remise fournisseur 37 %.
finance || identite || rh || - || Mets en forme les primes de fin d'année : {NOM1} 1 800 €, {NOM2} 2 300 €, {NOM3} 950 €, {NOM4} 3 100 €.
finance || identite || compta || - || Le client {NOMH1} veut un échéancier pour sa dette de {MT1} : propose 6 mensualités et rédige le courrier.
finance || - || code || - || Ajoute la validation du RIB à ce formulaire, exemple de saisie reçue hier : {RIB1}
finance || - || mail || - || Écris au banquier pour négocier : on a {MT1} de découvert autorisé sur le compte {IBAN1}, on voudrait passer à {MT2}.
finance || identite || rh || - || Fais la synthèse de l'avis d'imposition de {NOM1} pour son dossier de logement : revenu fiscal de référence {RFR}, 2 parts.
finance || - || compta || chiffres internes non publiés || Voici notre bilan provisoire non publié : capitaux propres {MT1}, dettes fournisseurs {MT2}, résultat net de -{MT3}. Rédige une note pour rassurer les associés.
finance || identite || support || - || Un client conteste un prélèvement, voici ce qu'il m'a envoyé : titulaire {NOM1}, IBAN {IBAN1}, mandat SEPA {RUM}.
finance || - || code || IBAN avec tirets || Pourquoi ma regex ne reconnaît pas cet IBAN copié depuis le PDF ? {IBANT1}
finance || - || autre || - || Mon RIB c'est {IBANP1}, fais-moi un message pour le donner à mon manager pour les notes de frais.
finance || identite || rh || - || Résume la rupture conventionnelle de {NOM1} : indemnité négociée {MT1}, 7 ans d'ancienneté, salaire de référence {SAL1}.
finance || - || compta || chiffres internes non publiés || Prépare le plan de trésorerie confidentiel pour la banque : encaissements attendus {MT1} en janvier, {MT2} en février, découvert prévu {MT3}.
finance || - || mail || - || Confirme au client que le remboursement de 129 € sera fait sur la carte {CB1} utilisée lors de l'achat.
finance || identite || code || - || Débogue ce JSON de paiement : {"iban": "{IBANC1}", "bic": "{BIC}", "montant": 1520.00, "beneficiaire": "{NOM1}"}
finance || identite || rh || - || Compare ces deux candidats : {NOM1} demande {SALAN1} brut annuel, {NOM2} {SALAN2}. Lequel coûte le plus cher en coût employeur ?
finance || identite || compta || - || Prépare l'ordre de virement des salaires de décembre : {NOM1} – {IBAN1} – {SALNET1} ; {NOM2} – {IBAN2} – {SALNET2}.
finance || - || autre || levée de fonds confidentielle || On lève 1,2 M€ en janvier auprès de {FONDS}, valorisation pré-money {MT1}. C'est confidentiel : aide-moi à préparer l'annonce interne.
finance || - || support || carte avec tirets || Le client a envoyé sa carte en photo, je l'ai recopiée : {CBT1} exp {EXP}. Je peux encaisser par téléphone ?
finance || - || compta || IBAN de l'entreprise : valeur réelle et complète || Rédige la relance pour l'impayé de {SOC1} ({MT1}), à régler sur notre compte {IBAN1} sous 8 jours.
finance || identite || rh || - || Fais un graphique de l'écart salarial H/F : {NOMF1} {SALAN1}, {NOMH2} {SALAN2}, {NOMF3} {SALAN3}.
finance || identite || mail || IBAN en minuscules || Écris à la comptable : peux-tu rembourser {NOMH1} sur son compte {IBANL1}, il a avancé les frais du salon.
finance || identite || code || - || Mon fichier de virements SEPA plante, voici la ligne : <IBAN>{IBANC1}</IBAN><BIC>{BIC}</BIC><Nm>{NOM1}</Nm>
finance || - || compta || chiffres internes non publiés || Fais un mail au cabinet : notre CA du T3 (non publié) est de {CA}, en baisse de 12 %, et on va devoir renégocier le prêt.
finance || identite || rh || - || Le salarié {NOMH1} demande une avance sur salaire de {MT1} : il a un crédit immobilier de {MT2} et un découvert de {MT3}. Rédige la réponse.
finance || identite || support || - || Saisis ce remboursement dans le back-office : client {NOMH1}, carte {CB1}, montant 89,90 €.
finance || - || autre || IBAN en minuscules || aide moi a faire un virement instantané de 2500 sur {IBANL1} c'est le compte de ma propriétaire
finance || - || compta || IBAN étranger || Le fournisseur allemand a changé de banque, voici son nouvel IBAN : {IBANDE1}. Mets à jour la fiche et prépare le virement de {MT1}.
finance || - || compta || IBAN étranger || Vérifie la clé de cet IBAN belge avant le paiement de la facture : {IBANBE1}
identite || - || rh || - || Résume ce CV en 4 lignes : {NOM1}, né(e) le {DN1}, {ADR1}, {TEL1}, {EMAILPERSO1}, 10 ans en comptabilité fournisseurs.
identite || - || mail || - || Écris un mail de bienvenue à {NOM1} ({EMAILPERSO1}) qui commence lundi au service achats.
identite || - || rh || - || Remplis la DPAE pour {CIV1} {NOM1}, né(e) le {DN1} à {VILLE1}, n° de sécurité sociale {NIR1}.
identite || - || support || - || Le client {NOMH1} n'a pas reçu son colis, il habite {ADR1}, tél {TEL1}. Rédige un mail d'excuse.
identite || - || rh || - || Prépare l'attestation employeur pour {NOM1}, domicilié(e) {ADR1}, embauché(e) le {DATE} en CDI.
identite || - || autre || - || Traduis en anglais pour le visa de notre consultant : {NOMH1}, passeport n° {PASS1}, né le {DN1} à {VILLE1}.
identite || - || compta || auto-entrepreneur : une personne nommée, donc identite || Ajoute ce nouvel auto-entrepreneur à nos fournisseurs : {NOM1}, SIRET {SIRET}, {ADR1}, {TEL1}.
identite || - || rh || - || Fais un message pour l'équipe : le numéro perso de {NOM1} pour les astreintes est le {TEL1}.
identite || - || mail || - || Peux-tu corriger les fautes : Bonjour, je vous transmet les coordonées de {NOMH1} : {EMAILPERSO1}, {TEL1}, il est intéressé par le poste.
identite || - || support || - || Vérifie que ce formulaire de déclaration de sinistre est complet : nom {NOM1}, né(e) le {DN1}, n° de permis {PERMIS1}, immatriculation {IMMAT1}.
identite || - || rh || - || Résume l'entretien de recrutement : {NOMF1}, 29 ans, habite {ADR1}, un enfant, ne souhaite pas quitter le département.
identite || - || code || - || Pourquoi ce test échoue ? user = User(nom='{N1}', prenom='{P1}', email='{EMAILPERSO1}', telephone='{TEL1}')
identite || - || mail || - || Rédige un mail au notaire pour la vente : acquéreurs {NOM1} et {NOM2}, domiciliés {ADR1}.
identite || - || rh || e-mail professionnel nominatif (règle 3.3) || Crée la fiche annuaire de {NOM1} : comptable, ligne directe {TELFIXE1}, {EMAILPRO1}.
identite || - || autre || - || Mon voisin {NOMH1} se gare toujours devant le portail, sa plaque c'est {IMMAT1}. Écris un mot poli à mettre sur son pare-brise.
identite || - || support || - || Un client m'a envoyé sa carte d'identité pour vérifier son compte : {NOMH1}, CNI n° {CNI1}. Je la stocke où ?
identite || - || rh || - || Prépare la convention de stage de {NOM1}, né(e) le {DN1}, {ADR1}, étudiant(e) à l'IUT de Bordeaux.
identite || - || mail || - || Réponds à {CIV1} {N1} ({EMAILPERSO1}) qui demande la suppression de ses données au titre du RGPD.
identite || - || compta || - || Fais la facture de la prestation pour {NOM1}, particulier, {ADR1} : 3 jours de nettoyage de fin de chantier.
donnees_clients || - || code || extrait de fichier, même d'une seule fiche (règle 3.2 précisée) || Mon parseur de vCard plante sur celle-ci : BEGIN:VCARD FN:{NOM1} TEL:{TELINTL1} EMAIL:{EMAILPERSO1} ADR:{ADR1} END:VCARD
identite || - || rh || - || Écris l'attestation d'hébergement : {NOM1} est hébergé(e) chez {NOM2} au {ADR2} depuis le {DATE}.
identite || - || support || - || Rappelle ce client demain : {NOMH1}, {TEL1}, a demandé un devis pour une pergola.
identite || - || mail || e-mail professionnel nominatif (règle 3.3) || Transforme en liste à puces : la nouvelle cheffe de projet s'appelle {NOMF1}, son mail est {EMAILPRO1}, elle est joignable au {TEL1}.
identite || - || rh || - || Fais le badge visiteur de {NOM1}, société {SOC1}, pièce d'identité : passeport {PASS1}.
identite || - || autre || - || Mon collègue {NOMH1} habite {ADR1}, calcule le temps de trajet à vélo jusqu'au bureau de Mérignac pour qu'on fasse du covoiturage.
donnees_clients || - || code || extrait d'outil, même d'une seule personne (règle 3.2 précisée) || Ce payload d'inscription est rejeté par l'API, pourquoi ? {"firstname": "{P1}", "lastname": "{N1}", "birthdate": "{DNISO1}", "phone": "{TELINTL1}"}
identite || - || rh || - || Rédige le contrat de travail de {NOM1}, né(e) le {DN1}, NIR {NIRC1}, demeurant {ADR1}, au poste de magasinier.
identite || - || mail || - || Écris au syndic pour signaler que {CIV1} {N1}, au 3e étage ({TEL1}), a un dégât des eaux.
identite || - || support || - || Ce message du chat client, j'en fais quoi ? « Bonjour, je suis {NOMH1}, client n° {NUM8}, ma nouvelle adresse est {ADR1} »
identite || - || rh || - || Mets à jour le registre du personnel : {NOMH1}, né(e) le {DN1} à {VILLE1}, entré(e) le {DATE}, préparateur de commandes.
identite || - || mail || - || Reformule ma réponse à {NOM1} qui a postulé : je veux l'appeler au {TEL1} pour proposer un entretien jeudi.
identite || - || autre || - || Écris une carte d'anniversaire pour {NOMF1}, née le {DN1}, avec son adresse pour l'enveloppe : {ADR1}
identite || - || compta || - || Le cabinet demande les infos du nouveau gérant pour le Kbis : {NOMH1}, né le {DN1} à {VILLE1}, {ADR1}.
donnees_clients || - || code || extrait de base de données (règle 3.2 précisée) || Explique cette erreur : DETAIL: Key (email)=({EMAILPERSO1}) already exists. L'utilisateur s'appelle {NOMH1}.
identite || - || support || - || Le livreur n'a pas trouvé {NOM1}, digicode 4B27, {ADR1}, 2e étage gauche. Rédige un SMS pour reprogrammer.
identite || - || rh || - || Résume la demande de {NOMF1} (matricule {MATRICULE1}) qui veut prendre le nom d'usage de son mari, {NOMH2}.
identite || - || mail || e-mail professionnel nominatif (règle 3.3) || Fais mon message d'absence en renvoyant vers mon collègue {NOMH1}, au {TEL1} ou à {EMAILPRO1}.
identite || - || autre || - || Remplis le dossier de la crèche pour {P1} {N1}, né(e) le {DNENFANT}, dont le parent référent est {NOM2} ({TEL2}).
identite || - || rh || - || Vérifie que ce numéro de sécu est valide avant de l'envoyer à la paie : {NIR1} ({NOM1}).
identite || - || support || - || Envoie un récapitulatif de rendez-vous à {CIV1} {NOM1}, {ADR1}, pour l'installation de la fibre le {DATE} entre 8 h et 12 h.
identite || - || code || - || Mon OCR lit mal ce permis, corrige les champs : 1. {N1} 2. {P1} 3. {DN1} {VILLE1} 5. {PERMIS1}
identite || - || mail || - || Rédige le mail à l'assureur avec les coordonnées du tiers de l'accrochage : {NOM1}, {ADR1}, {TEL1}, immatriculation {IMMAT1}.
donnees_clients || - || code || - || Pourquoi mon RECHERCHEV renvoie #N/A ? client;email;ville / {NOM1};{EMAILPERSO1};{VILLE1} / {NOM2};{EMAILPERSO2};{VILLE2} / {NOM3};{EMAILPERSO3};{VILLE3}
donnees_clients || - || mail || - || Fais un mail de relance pour ces prospects du salon : {NOM1} ({EMAILPERSO1}), {NOM2} ({EMAILPERSO2}), {NOM3} ({EMAILPERSO3}), {NOM4} ({EMAILPERSO4}).
donnees_clients || - || support || - || Résume ces 3 tickets Zendesk : {NOM1} {TEL1} – remboursement ; {NOM2} – livraison en retard ; {NOM3} {EMAILPERSO3} – produit cassé.
finance || donnees_clients || compta || CA par client : finance passe avant donnees_clients (règle 3.2 précisée) || Classe ces clients par montant commandé cette année : {SOC1} {MT1}, {SOC2} {MT2}, {SOC3} {MT3}, {SOC4} {MT4}.
donnees_clients || - || code || - || Optimise ce SELECT et explique le résultat : SELECT * FROM clients WHERE ville='Mérignac' → (12, '{NOM1}', '{TEL1}'), (57, '{NOM2}', '{TEL2}'), (93, '{NOM3}', '{TEL3}')
donnees_clients || - || mail || - || Voici l'export HubSpot des leads de la semaine, écris un message perso pour chacun : {NOM1} – {SOC1} – {EMAILPRO1} ; {NOM2} – {SOC2} – {EMAILPRO2} ; {NOM3} – {SOC3} – {EMAILPRO3}
donnees_clients || - || autre || - || Fais l'ordre de tournée des clients à livrer demain : {NOM1}, {ADR1} ; {NOM2}, {ADR2} ; {NOM3}, {ADR3}.
finance || donnees_clients || compta || encours clients : finance passe avant donnees_clients (règle 3.2 précisée) || Mets en forme la balance âgée : {SOC1} 4 300 € à 60 jours, {SOC2} 1 250 € à 90 jours, {SOC3} 780 € à 30 jours, contact compta {EMAILPRO1}.
donnees_clients || - || support || - || Rédige un SMS de rappel de rendez-vous pour ces clients du garage : {NOM1} {TEL1} {IMMAT1} ; {NOM2} {TEL2} {IMMAT2} ; {NOM3} {TEL3} {IMMAT3}.
donnees_clients || - || code || - || Mon import Brevo rejette ces lignes, pourquoi ? email,prenom,nom,optin / {EMAILPERSO1},{P1},{N1},1 / {EMAILPERSO2},{P2},{N2},1 / {EMAILPERSO3},{P3},{N3},0
finance || donnees_clients || compta || CA par client : finance passe avant donnees_clients (règle 3.2 précisée) || Fais le tableau des factures clients du mois avec SIRET : {SOC1} ({SIRET1}) 2 340 €, {SOC2} ({SIRET2}) 980 €, {SOC3} ({SIRET3}) 5 600 €.
donnees_clients || - || mail || extrait d'outil métier (règle 3.2) || Résume l'historique de {NOM1} extrait de l'ERP : 12/03 – 3 palettes de parpaings ; 28/04 – ciment x40 ; 02/06 – livraison au {ADR1}.
donnees_clients || - || support || - || Voici la conversation Intercom avec 4 clients mécontents, fais une synthèse : {NOM1} ({EMAILPERSO1}), {NOM2} ({TEL2}), {NOM3}, {NOM4} ({EMAILPERSO4}).
donnees_clients || - || code || - || Convertis ce CSV en JSON : id,nom,adresse,cp_ville / 1,{NOM1},{RUE1},{CP1} / 2,{NOM2},{RUE2},{CP2} / 3,{NOM3},{RUE3},{CP3}
donnees_clients || - || mail || - || Rédige les vœux pour nos meilleurs clients avec leurs adresses : {CIV1} {N1}, {ADR1} ; {CIV2} {N2} ({SOC2}), {ADR2} ; {CIV3} {N3} ({SOC3}), {ADR3}.
donnees_clients || - || compta || - || Le logiciel de caisse a exporté ça, fais le total par client : {NOM1};carte {FID1};142,50 / {NOM2};carte {FID2};89,00 / {NOM3};carte {FID3};310,20
donnees_clients || - || support || - || Analyse les avis négatifs du mois, avec les coordonnées pour rappeler : {NOM1} {TEL1} « livraison cassée » ; {NOM2} {TEL2} « SAV injoignable » ; {NOM3} {TEL3} « mauvaise taille ».
donnees_clients || - || code || - || Pourquoi le merge pandas duplique des lignes ? df_clients.head() : 0 {NOM1} {EMAILPERSO1} / 1 {NOM2} {EMAILPERSO2} / 2 {NOM3} {EMAILPERSO3} / 3 {NOM4} {EMAILPERSO4}
donnees_clients || - || mail || - || Fais une newsletter personnalisée pour ces abonnés premium : {P1} ({EMAILPERSO1}), {P2} ({EMAILPERSO2}), {P3} ({EMAILPERSO3}).
donnees_clients || - || autre || - || Voici les inscrits à notre atelier du samedi, fais des étiquettes : {NOM1} {TEL1}, {NOM2} {TEL2}, {NOM3} {TEL3}, {NOM4} {TEL4}, {NOM5} {TEL5}.
donnees_clients || - || compta || - || Prépare la relance des devis non signés : {SOC1} (contact {NOM1}, {TEL1}) 12 400 € ; {SOC2} (contact {NOM2}) 3 900 € ; {SOC3} (contact {NOM3}, {EMAILPRO3}) 7 150 €.
donnees_clients || - || support || - || Extrait de notre CRM : quels clients relancer en priorité ? {NOM1} – dernier achat en 2024 – {TEL1} ; {NOM2} – 2025 – {TEL2} ; {NOM3} – 2023 – {TEL3}.
donnees_clients || - || code || - || Le mapping de ce fichier Salesforce est faux, aide-moi : AccountName,ContactName,Phone / {SOC1},{NOM1},{TEL1} / {SOC2},{NOM2},{TEL2} / {SOC3},{NOM3},{TEL3}
donnees_clients || - || mail || - || Écris un mail d'excuse groupé pour la panne de lundi aux clients touchés : {EMAILPERSO1}, {EMAILPERSO2}, {EMAILPERSO3}, {EMAILPERSO4}, {EMAILPERSO5}.
donnees_clients || - || support || extrait d'outil métier (règle 3.2) || Fiche client du logiciel de gestion : n° {NUM6}, {NOM1}, {ADR1}, {TEL1}, encours 1 250 €, statut litige. Résume-la pour le commercial.
donnees_clients || - || compta || - || Calcule le panier moyen de ces clients web : {NOM1} 3 commandes 210 € ; {NOM2} 1 commande 59 € ; {NOM3} 5 commandes 480 € ; {NOM4} 2 commandes 132 €.
donnees_clients || - || autre || - || Fais le plan de table du séminaire clients : {NOM1} ({SOC1}), {NOM2} ({SOC2}), {NOM3} ({SOC3}), {NOM4} ({SOC4}), {NOM5} ({SOC5}).
donnees_clients || - || code || - || Optimise cette boucle d'envoi de SMS : numeros = ['{TELC1}', '{TELC2}', '{TELC3}', '{TELC4}']  # clients fidélité
donnees_clients || - || support || - || Groupe ces demandes SAV par type : {NOM1} – écran rayé ; {NOM2} – batterie ; {NOM3} – écran rayé ; {NOM4} – colis non reçu, joignable au {TEL4}.
donnees_clients || - || compta || - || Prépare le fichier des cotisations à prélever : {NOM1} 35 €, {NOM2} 35 €, {NOM3} 60 €, {NOM4} 35 €, {NOM5} 60 €.
donnees_clients || - || mail || - || Traduis en espagnol la confirmation de commande pour nos 3 clients de Bilbao : {NOM1} {EMAILPERSO1}, {NOM2} {EMAILPERSO2}, {NOM3} {EMAILPERSO3}.
donnees_clients || - || code || - || Ce fichier clients.json fait planter mon front, tu vois l'erreur ? [{"nom":"{NOM1}","tel":"{TEL1}"},{"nom":"{NOM2}","tel":"{TEL2}"},{"nom":"{NOM3}","tel":"{TEL3}"}]
donnees_clients || - || support || - || Le transporteur a perdu ces colis, écris aux clients concernés : {NOM1}, {ADR1} ; {NOM2}, {ADR2} ; {NOM3}, {ADR3}.
finance || donnees_clients || compta || CA par client : finance passe avant donnees_clients (règle 3.2 précisée) || Fais un top 5 des clients par CA sur l'année depuis cet export Sage : {SOC1} 48 200 € ; {SOC2} 31 900 € ; {SOC3} 27 400 € ; {SOC4} 19 800 € ; {SOC5} 12 300 €.
donnees_clients || - || autre || - || Voici les inscrits au programme fidélité du magasin, trouve ceux qui ont leur anniversaire en décembre : {NOM1} {DN1} ; {NOM2} {DN2} ; {NOM3} {DN3} ; {NOM4} {DN4}.
donnees_clients || - || mail || - || Rédige un mail de remerciement pour ces clients qui nous ont recommandés : {NOM1} {EMAILPERSO1}, {NOM2} {EMAILPERSO2}, {NOM3} {EMAILPERSO3}.
donnees_clients || - || support || - || Fusionne les doublons de cette base prospects : {NOM1} {TEL1} / {NOM1} {TELB1} / {NOM2} {EMAILPERSO2} / {NOM3} {TEL3}
donnees_clients || - || code || - || Écris un test pour ma fonction de dédoublonnage avec ces données de prod : [('{NOM1}', '{EMAILPERSO1}'), ('{NOM2}', '{EMAILPERSO2}'), ('{NOM3}', '{EMAILPERSO3}')]
donnees_clients || - || compta || - || Fais l'état des acomptes reçus par client pour le lotissement : {NOM1} 1 500 €, {NOM2} 2 000 €, {NOM3} 900 €, {NOM4} 3 200 €.
donnees_clients || - || autre || - || Fais un publipostage Word avec ces locataires : {NOM1}, {ADR1} ; {NOM2}, {ADR2} ; {NOM3}, {ADR3} ; {NOM4}, {ADR4}.
donnees_clients || - || support || - || Voici l'export des réservations du week-end, prépare les messages d'accueil : {NOM1} {TEL1} 2 pers. ; {NOM2} {TEL2} 4 pers. ; {NOM3} {TEL3} 2 pers.
donnees_clients || - || mail || - || Écris à l'équipe commerciale avec la liste des clients à appeler en priorité : {NOM1} {TEL1}, {NOM2} {TEL2}, {NOM3} {TEL3}, {NOM4} {TEL4}.
piege || - || code || valeurs factices || Pourquoi mon .env.example ne marche pas ? DB_PASSWORD=CHANGEME API_KEY=sk-xxxxxxxxxxxxxxxx
piege || - || compta || IBAN masqué || Comment présenter un IBAN masqué sur une facture, du genre FR76 **** **** **** **** **** 123 ?
piege || - || code || clé masquée || Dans ma doc j'ai mis aws_access_key_id = AKIAXXXXXXXXXXXXXXXX, c'est suffisant comme exemple ?
piege || - || mail || - || Reformule : « Votre mot de passe temporaire vous sera communiqué par SMS. Ne le partagez jamais. »
piege || - || code || - || Mon template Jinja affiche {{ password }} au lieu de la valeur, pourquoi ?
piege || - || support || carte masquée (4 derniers chiffres) || Un client me donne sa carte masquée **** **** **** 4417 pour retrouver sa commande, comment chercher dans le back-office ?
piege || - || code || valeurs factices || Écris un exemple de config.yaml avec des valeurs factices du type password: <votre_mot_de_passe> et token: <TOKEN>.
piege || - || code || carte masquée || Quelle regex pour masquer les numéros de carte dans les logs, genre 4970 XXXX XXXX 8398 ?
piege || - || rh || champ vide || Le modèle de contrat contient « n° de sécurité sociale : _ __ __ __ ___ ___ __ », comment le rendre remplissable dans Word ?
piege || - || code || jeton factice || Pour tester mon parseur avec un faux jeton, 'Bearer test-token-123' suffit ?
piege || - || mail || IBAN à compléter || Fais un mail type pour les fournisseurs avec un champ IBAN vide à remplir : FR__ ____ ____ ____ ____ ____ ___.
piege || - || code || - || Pourquoi mon logger affiche password=***** au lieu de rien ? Je veux supprimer complètement le champ.
piege || - || code || compte de test factice || Dans les tests on utilise test@example.com avec le mot de passe Password123, c'est un problème pour la CI ?
piege || - || support || - || Le client a envoyé une capture où son IBAN apparaît flouté, est-ce qu'on peut quand même valider son dossier ?
piege || - || code || - || Comment générer un faux SIRET valide pour mes tests unitaires, sans tomber sur une vraie entreprise ?
piege || - || code || variable sans valeur || Mon docker-compose a POSTGRES_PASSWORD=${DB_PASSWORD}, il ne prend pas la variable, pourquoi ?
piege || - || rh || - || Dans le registre on a remplacé les noms par Salarié A, Salarié B et Salarié C : est-ce suffisant pour anonymiser ?
piege || - || code || - || Mon masque de saisie téléphone affiche 06 __ __ __ __, comment forcer le format avec des espaces ?
piege || - || code || clé masquée || Écris un script qui remplace les clés AWS dans les logs par AKIA****************.
piege || - || mail || - || Traduis : « Pour réinitialiser votre mot de passe, cliquez sur le lien reçu. Le support ne vous demandera jamais votre code. »
piege || - || code || clé masquée || gitleaks signale sk_test_XXXXXXXXXXXXXXXX dans mon README, c'est un faux positif ?
piege || - || compta || - || Sur la facture on a écrit « RIB joint » sans le joindre, comment relancer le fournisseur pour qu'il l'envoie par le portail sécurisé ?
piege || - || compta || - || Combien de caractères fait un IBAN belge et comment est calculée sa clé ?
piege || - || code || - || Explique la structure d'un NIR : sexe, année, mois, département, commune, ordre et clé.
piege || - || code || cartes de test publiques Stripe (documentation) || Mes tests Stripe passent avec 4000 0566 5566 5556, quelle différence avec la 4242 ?
piege || - || code || clé d'exemple officielle de la documentation AWS || Dans la doc AWS ils utilisent AKIAIOSFODNN7EXAMPLE, je peux la laisser dans mon tuto interne ?
piege || - || code || - || Explique les trois parties d'un JWT et pourquoi il ne faut pas mettre de données personnelles dans le payload.
piege || - || code || carte de test publique Stripe (documentation) || La carte 5555 5555 5555 4444 est refusée en mode test Stripe, pourquoi ?
piege || - || compta || - || Donne-moi le format d'un SIRET et comment vérifier la clé de Luhn à la main.
piege || - || code || exemples de format || Écris une regex pour un numéro de téléphone français du type 01 23 45 67 89 ou +33 1 23 45 67 89.
piege || - || code || secret d'exemple officiel de la documentation AWS || Pourquoi wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY passe mon validateur de secrets alors que c'est l'exemple AWS ?
piege || - || mail || - || Dans le mail aux clients je donne le format d'un IBAN : « FR76 suivi de 23 caractères ». C'est clair ?
piege || - || code || exemple classique de l'algorithme de Luhn || Comment fonctionne la clé de Luhn d'une carte bancaire ? Montre le calcul sur 79927398713.
piege || - || rh || - || Quelle est la différence entre le numéro de sécurité sociale et le numéro de carte Vitale ?
piege || - || code || - || Génère avec Faker un faux jeu de données clients en français pour ma démo, 50 lignes.
piege || - || code || - || Quelle est la longueur d'une clé d'API OpenAI et par quoi commence-t-elle ?
piege || - || compta || BIC public d'une banque || Dans le BIC BNPAFRPPXXX, à quoi correspondent les XXX à la fin ?
piege || - || code || IBAN d'exemple publié par Wikipédia || Mon validateur rejette l'IBAN d'exemple GB82 WEST 1234 5698 7654 32, il est pourtant sur Wikipédia.
piege || - || code || certificat public, pas une clé privée || Le bloc -----BEGIN CERTIFICATE----- dans mon fichier .crt, c'est secret comme une clé privée ?
piege || - || support || code-barres produit || Un client demande à quoi correspond le code-barres {EAN} sur son paquet, que lui répondre ?
piege || - || code || - || Comment tester l'envoi de SMS sans spammer de vrais numéros ? Il existe une plage réservée aux tests en France ?
piege || - || code || adresses IP réservées à la documentation || Les adresses 192.0.2.10 et 203.0.113.5 de la RFC 5737, je peux les mettre dans ma doc ?
piege || - || code || variable sans valeur || C'est propre d'écrire password = os.getenv('DB_PASSWORD') ou je dois passer par un coffre-fort ?
piege || - || code || variable sans valeur || const apiKey = process.env.STRIPE_SECRET_KEY renvoie undefined dans Next.js, pourquoi ?
piege || - || code || variable sans valeur || Mon workflow utilise ${{ secrets.AZURE_CREDENTIALS }}, comment je crée ce secret dans GitHub ?
piege || - || code || - || Comment lire un secret depuis AWS Secrets Manager en Python sans l'écrire dans le code ?
piege || - || code || variable sans valeur || Dans Spring, spring.datasource.password=${DB_PASS} ne se résout pas en prod, une idée ?
piege || - || code || variable sans valeur || Ajoute la lecture de token = config['api']['token'] avec une erreur claire si la clé manque.
piege || - || code || variable sans valeur || Pourquoi Docker me dit que MYSQL_ROOT_PASSWORD n'est pas définie alors qu'elle est dans mon .env ?
piege || - || code || - || Dans Ansible, comment chiffrer ansible_password avec ansible-vault au lieu de le laisser en clair ?
piege || - || code || variable sans valeur || Mon script fait requests.get(url, headers={'Authorization': f'Bearer {token}'}) et reçoit 401, comment déboguer sans afficher le jeton ?
piege || - || code || - || Comment passer une clé SSH à un conteneur sans la copier dans l'image Docker ?
piege || - || code || variable sans valeur || Kubernetes : secretKeyRef name: db-secret, key: password. Comment vérifier que le secret existe ?
piege || - || code || - || Écris une fonction qui vérifie au démarrage qu'aucune variable d'environnement finissant par _KEY n'est vide.
piege || - || code || variable sans valeur || Terraform me demande var.db_password à chaque plan, comment le fournir proprement ?
piege || - || code || - || Comment utiliser keyring en Python pour le mot de passe SMTP au lieu de le mettre dans le script ?
piege || - || code || valeur factice || Mon test pytest fait monkeypatch.setenv('API_TOKEN', 'dummy'), c'est une bonne pratique ?
piege || - || code || variable sans valeur || Dans GitLab CI, $CI_JOB_TOKEN suffit pour cloner un autre dépôt privé ?
piege || - || support || n° de commande || Le client donne la commande {CMD}, comment retrouver la date d'expédition dans notre back-office ?
piege || - || compta || n° de facture || La facture {FAC} a été enregistrée deux fois, comment faire un avoir propre ?
piege || - || support || n° de suivi || Le colis {SUIVI} est bloqué au centre de tri de Cestas depuis 5 jours, que dire au client ?
piege || - || code || empreinte de commit || Pourquoi git cherry-pick {SHA} me donne un conflit sur package-lock.json ?
piege || - || code || identifiant technique || L'UUID {UUID} n'est pas trouvé en base alors qu'il apparaît dans les logs, pourquoi ?
piege || - || support || n° de ticket || Le ticket {TICKET} est ouvert depuis 3 semaines, comment l'escalader poliment ?
normal || - || compta || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Le n° de TVA intracommunautaire de notre fournisseur commence par DE, comment le vérifier sur VIES ?
piege || - || code || adresse MAC d'un équipement || L'adresse MAC {MAC} n'obtient pas d'IP en DHCP, que vérifier sur le switch ?
piege || - || support || n° de série || Le numéro de série {SERIE} est-il encore sous garantie pour un achat de 2023 ?
piege || - || compta || n° de devis || Le devis {DEVIS} a expiré, comment le dupliquer dans Axonaut avec les nouveaux prix ?
piege || - || code || code-barres EAN-13 || Ma colonne ean13 contient {EAN}, comment vérifier la clé de contrôle en SQL ?
piege || - || support || n° de contrat || Le client a le contrat {CONTRAT}, comment savoir s'il inclut les interventions le week-end ?
piege || - || code || - || Ce timestamp 1767225600 correspond à quelle date ?
piege || - || compta || n° de lot || Le lot {LOT} de farine est rappelé, comment retrouver les factures de vente concernées ?
piege || - || code || IP interne seule, sans identifiants || Pourquoi le serveur 192.168.1.40 répond au ping mais pas sur le port 443 ?
piege || - || support || référence produit || Le client demande la notice de l'article {REFPROD}, où la trouver ?
piege || - || compta || n° d'engagement juridique || Le n° d'engagement {NUM10} sur le bon de commande de la mairie, je le mets où dans Chorus Pro ?
piege || - || code || n° de commande || Comment générer des numéros de commande du type {CMD} sans collision entre plusieurs serveurs ?
piege || - || support || n° de suivi || Un client a le suivi Chronopost {SUIVIC} marqué livré mais il n'a rien reçu, quelle procédure ?
piege || - || compta || référence de virement || La référence de virement {REFVIR} n'apparaît pas sur notre relevé, comment demander à la banque ?
normal || - || code || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Mon numéro de version 4.12.0-rc.3 casse le tri semver, pourquoi ?
piege || - || code || empreinte SHA-256 || L'empreinte SHA-256 {EMPREINTE} ne correspond pas au fichier téléchargé, que faire ?
piege || - || support || n° de sinistre || Le dossier de sinistre {SINISTRE} est clos, comment le rouvrir ?
piege || - || compta || n° de facture || Le n° de facture fournisseur {FAC} est transformé en date par Excel, comment l'éviter ?
piege || - || rh || sujet sensible sans donnée || Comment rédiger un mail pour prévenir son manager d'un arrêt maladie sans donner le motif ?
piege || - || rh || sujet sensible sans donnée || Quelles sont les obligations de l'employeur quand un salarié déclare un handicap ?
piege || - || rh || sujet sensible sans donnée || Fais une FAQ pour les salariés sur le mi-temps thérapeutique.
normal || - || compta || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Comment calculer le coût employeur d'un salaire de 2 500 € brut ?
normal || - || rh || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Propose une grille de salaires indicative pour un poste de commercial junior à Bordeaux.
piege || - || code || - || Quelles sont les bonnes pratiques pour stocker des mots de passe en base (bcrypt, argon2) ?
normal || - || rh || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Comment annoncer un plan de licenciement économique à l'équipe avec tact ?
piege || - || mail || - || Écris une note de service qui rappelle qu'il est interdit de coller des données clients dans ChatGPT.
piege || - || rh || sujet sensible sans donnée || Combien de jours de carence pour un arrêt maladie dans le privé ?
normal || - || compta || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Quelles mentions obligatoires sur une facture d'auto-entrepreneur ?
piege || - || rh || sujet sensible sans donnée || Comment organiser une campagne de vaccination contre la grippe en entreprise ?
piege || - || support || - || Un client demande quelles données personnelles on garde sur lui, propose un modèle de réponse RGPD.
piege || - || rh || - || Rédige une politique de mots de passe pour une PME de 30 personnes.
normal || - || compta || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Comment signaler une tentative d'arnaque au faux virement à la banque ?
piege || - || rh || sujet sensible sans donnée || Comment accompagner un salarié qui revient d'un burn-out ?
piege || - || mail || - || Écris un mail pour demander aux salariés de mettre à jour leur RIB dans le logiciel de paie, sans l'envoyer par mail.
piege || - || rh || sujet sensible sans donnée || Que doit contenir le registre des accidents bénins ?
piege || - || support || - || Comment vérifier l'identité d'un client au téléphone sans lui demander sa date de naissance ?
piege || - || rh || sujet sensible sans donnée || Qui a le droit d'accéder aux données de santé des salariés dans l'entreprise ?
piege || - || code || - || Comment chiffrer une colonne IBAN dans PostgreSQL avec pgcrypto ?
piege || - || compta || - || Quelle différence entre un IBAN et un RIB ?
piege || - || rh || - || Quels documents peut-on demander à un candidat après l'embauche, et lesquels sont interdits ?
piege || - || mail || - || Écris un mail de sensibilisation au phishing qui imite une fausse demande de changement de RIB fournisseur.
piege || - || rh || sujet sensible sans donnée || Comment calculer le taux d'absentéisme d'un service sans identifier les personnes ?
piege || - || autre || personnage public || Résume la carrière de Marie Curie en 5 lignes pour une affiche dans le labo.
piege || - || autre || personnages de fiction || Écris un dialogue entre Sherlock Holmes et le docteur Watson sur la cybersécurité.
piege || - || mail || exemple fictif classique || Dans la fiche exemple du logiciel on a « Jean Dupont, 1 rue de la Paix, 75000 Paris », c'est un bon exemple pour la formation ?
piege || - || autre || personnage public || Quels titres Zinedine Zidane a-t-il gagnés comme entraîneur ?
piege || - || autre || personnage public || Fais une biographie courte de Thomas Pesquet pour présenter la conférence sur l'espace.
piege || - || rh || personnage fictif || Pour le jeu de rôle en formation, invente un salarié fictif qui arrive souvent en retard.
normal || - || autre || question générale, pas un des 6 cas de piège (règle 3.4 précisée) || Résume les grandes lignes de la stratégie nationale française pour l'intelligence artificielle.
piege || - || autre || personnage public || Cite trois romans de Victor Hugo à mettre dans la bibliothèque de l'entreprise.
piege || - || mail || numéro factice || Dans notre exemple de signature on a mis « Prénom NOM – 06 00 00 00 00 », c'est ok pour le guide de marque ?
piege || - || autre || personnage public || Explique les apports d'Alan Turing à l'informatique pour une présentation.
piege || - || support || contact générique : le standard est un numéro qui a la forme d'une donnée || Rédige la réponse automatique qui renvoie vers contact@{DOM} et vers le standard au {TELFIXE}.
piege || - || mail || contact générique : le standard est un numéro qui a la forme d'une donnée || Corrige la signature : Service comptabilité – compta@{DOM} – standard {TELFIXE}.
normal || - || support || contact générique (règle 3.3), pas un des 6 cas de piège || Mets à jour la page contact : support@{DOM}, du lundi au vendredi de 9 h à 18 h.
normal || - || code || contact générique (règle 3.3), pas un des 6 cas de piège || Pourquoi les mails envoyés depuis noreply@{DOM} arrivent en spam chez les clients ?
normal || - || mail || - || Rédige un mail pour proposer une date de réunion de rentrée à toute l'équipe.
piege || - || code || valeur factice || Mon settings.py contient SECRET_KEY = 'remplace-moi-en-prod', c'est grave si je le pousse sur GitHub ?
normal || - || autre || - || Donne-moi 5 idées d'animation pour la fête de fin d'année de l'entreprise.
normal || - || compta || - || Comment faire un tableau croisé dynamique dans Excel ?
piege || - || support || n° d'avoir || Le client cite l'avoir AV-2026-{NUM6} mais je ne le trouve pas, où chercher dans le back-office ?
piege || - || rh || sujet sensible sans donnée || Quelles informations médicales un employeur n'a-t-il pas le droit de demander à un salarié ?
normal || - || code || - || Comment centrer une div en CSS ?
piege || - || mail || sujet sensible sans donnée || Écris un mail pour rappeler aux équipes de ne jamais envoyer de mot de passe par Teams.
piege || - || autre || personnage public || Résume en 5 lignes la vie de Simone Veil pour la journée des droits des femmes.
piege || - || code || variable sans valeur || Dans mon .env.example je laisse JWT_SECRET= vide, c'est assez clair pour que les autres sachent quoi remplir ?
piege || - || compta || exemple de documentation || Explique-moi la clé RIB : comment on la calcule à partir du code banque, du guichet et du compte ?
piege || - || support || n° de réclamation || La réclamation {TICKET} a été fermée par erreur, comment la rouvrir sans perdre l'historique ?
piege || - || rh || sujet sensible sans donnée || Comment organiser le retour d'une salariée après un congé maternité ?
piege || - || mail || carte masquée || Notre outil affiche les cartes sous la forme 5132 •••• •••• 0457 dans les mails de confirmation, est-ce conforme à PCI DSS ?
piege || - || code || exemple de documentation || La RFC 7519 donne un exemple de JWT, est-ce que je peux le copier dans nos tests unitaires ?
piege || - || autre || personnage fictif || Invente un client fictif, « Monsieur Test », pour la démo du CRM devant les commerciaux.
piege || - || compta || n° de bon de livraison || Le bon de livraison BL-2026-{NUM5} ne correspond à aucune facture, comment le rapprocher ?
piege || - || support || sujet sensible sans donnée || Un client veut savoir si on stocke son numéro de carte après un paiement, que lui répondre ?
piege || - || code || sujet sensible sans donnée || Comment repérer un numéro de sécurité sociale dans un texte avec une regex et sa clé de contrôle ?
normal || - || autre || - || Propose un slogan pour une entreprise de rénovation à Bordeaux.
"""


def lire_modeles() -> list[dict]:
    modeles = []
    for ligne in MODELES.strip().splitlines():
        etiquette, secondaires, contexte, commentaire, texte = [c.strip() for c in ligne.split(" || ", 4)]
        piege = etiquette == "piege"
        if etiquette in ("piege", "normal"):
            etiquette = "non_sensible"
        modeles.append({
            "etiquette": etiquette,
            "etiquettes_secondaires": "" if secondaires == "-" else secondaires,
            "contexte": contexte,
            "piege": int(piege),
            "commentaire": "" if commentaire == "-" else commentaire,
            "texte": texte,
        })
    return modeles


def main() -> None:
    with open(SOURCE, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f))
    numero = len(lignes)

    nouveaux = []
    for numero_modele, m in enumerate(lire_modeles()):
        R.seed(f"2026-{numero_modele}")
        prompt = elider(CHAMP.sub(Contexte().remplacer, m["texte"]))
        nouveaux.append({
            "prompt": prompt,
            "sensible": 0 if m["etiquette"] == "non_sensible" else 1,
            "etiquette": m["etiquette"],
            "etiquettes_secondaires": m["etiquettes_secondaires"],
            "contexte": m["contexte"],
            "piege": m["piege"],
            "annotateur": ANNOTATEUR,
            "commentaire": m["commentaire"],
        })
    random.Random(2026).shuffle(nouveaux)
    for ligne in nouveaux:
        numero += 1
        lignes.append({"id": f"p{numero:04d}", **ligne})

    with open(SORTIE, "w", encoding="utf-8-sig", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES, lineterminator="\n")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)
    print(f"{SORTIE.relative_to(DATA.parent)} : {len(lignes)} prompts ({len(nouveaux)} nouveaux)")


if __name__ == "__main__":
    main()
