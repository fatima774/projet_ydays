# rules/

Règles de détection écrites par la team cyber : expressions régulières des données sensibles, listes de sites d'IA, critères des paquets suspects.

Chaque règle est documentée : ce qu'elle repère, un exemple qui doit déclencher, un exemple qui ne doit pas déclencher.

**Responsables :** Aloïs, Arno.

## Fichiers

| Fichier | Contenu |
| --- | --- |
| `m1.yaml` | Module 1 : 11 règles (IBAN, carte bancaire, n° de sécu, clé API, mot de passe, pièce d'identité, adresse postale, date de naissance, téléphone, e-mail, SIRET) avec motif, validation, exceptions, priorité, action et exemples |
| `m1_detect.py` | Charge `m1.yaml` et expose `detect(texte)` ; lance aussi les tests des exemples |
| `evaluer_m1.py` | Passe les règles sur `data/prompts_v1.csv` et liste les ratés et fausses alertes (résultats : `docs/erreurs-m1.md`) |
| `sites_ia.yaml` | Domaines des sites et API d'IA que le proxy doit surveiller |
| `m2.yaml` | Module 2 : paquets inventés (Kiliann) |

## Vérifier les règles

```bash
pip install pyyaml
python rules/m1_detect.py --test
```

Chaque exemple `declenche` doit être détecté par sa règle, chaque exemple `ne_declenche_pas` ne doit pas l'être. Toute modification de `m1.yaml` doit garder tous les exemples OK (`104/104` aujourd'hui).

Puis vérifier qu'on ne perd rien sur le jeu de prompts étiqueté :

```bash
python rules/evaluer_m1.py
```

Aujourd'hui : 67/90 prompts sensibles trouvés, 0 fausse alerte sur 60.

## Tester un texte

```bash
python rules/m1_detect.py "Mon IBAN est FR78 1009 6180 0409 4909 3295 718"
```

## Utiliser depuis le proxy

```python
from rules.m1_detect import detect, mask_text

findings = detect(prompt)          # liste de dicts : regle, priorite, action, score, debut, fin, extrait_masque
prompt_masque = mask_text(prompt, findings)
```

La valeur en clair n'est jamais renvoyée : seulement sa position et un extrait masqué (voir `docs/rgpd.md`).

## Formats et exemples publics

- **Séparateurs** : les numéros sont reconnus avec des espaces, des tirets ou des points (`FR78-1009-…`, `4970.7156.…`, `06-45-78-12-90`, `2-88-07-33-…`), en majuscules ou minuscules.
- **Exemples publics ignorés** : les cartes de test (`4242 4242 4242 4242`, `4111…`), l'IBAN d'exemple des banques (`FR76 3000 6000 0112 3456 7890 189`), la clé AWS de la doc, le JWT de jwt.io et les adresses `@example.com` ne déclenchent pas (champ `exceptions` de `m1.yaml`), comme le prévoit le guide d'annotation. **Pour la démo, utiliser les numéros générés des exemples de `m1.yaml`.**

## Résumé des règles M1

| Règle | Validation | Priorité | Action |
| --- | --- | --- | --- |
| IBAN | clé modulo 97 | critique | bloquer |
| Carte bancaire | Luhn + préfixe Visa/Mastercard/Amex | critique | bloquer |
| N° de sécu (NIR) | clé de contrôle (97 − n mod 97, Corse 2A/2B) | critique | bloquer |
| Clé API | entropie ≥ 3 bits/car., pas un `YOUR_TOKEN_HERE` (OpenAI, AWS, GitHub, Stripe, Bearer, webhooks, `client_secret=`…) | critique | bloquer |
| Mot de passe | mot-clé (ou URL `://user:mdp@`) + lettre et chiffre/symbole | haute | masquer |
| Pièce d'identité | mot-clé passeport / CNI / permis + n°, plaque AB-123-CD | haute | masquer |
| Adresse postale | n° + voie + code postal + ville | moyenne | masquer |
| Date de naissance | « né le » / « date de naissance » + date | moyenne | masquer |
| Téléphone FR | format | moyenne | masquer |
| E-mail | format | moyenne | masquer |
| SIRET | Luhn (exception La Poste) | basse | alerter |
