# Interface `detect(texte)` : proxy ↔ détection

Carte #52 (Arno + Nolan). Version 1.0 du 12/11/2026 : réponses de Nolan intégrées, **à relire par Arno** (pull request).
Version 1.1 du 02/12/2026 (Imad, cartes 25-27) : ajout de l'étage Presidio, valeur `source = "presidio"`.
Version 1.2 du 02/12/2026 (Nolan, carte S3 · 24) : le modèle passe derrière une option, désactivée par défaut.
Code : `detection/detect.py`

## Le principe

```
Navigateur ──► proxy (mitmproxy + addon)
                 │ 1. extrait le prompt de la requête (décodé)
                 │ 2. appelle detect(texte)
                 │ 3. décide : bloquer / masquer / alerter / laisser passer
                 │ 4. écrit un événement pour le SIEM
                 ▼
               l'IA (chatgpt.com, ...)
```

Le proxy ne connaît que `detect(texte)`. Derrière, `detection/detect.py` appelle :

1. les **règles** d'Aloïs (`rules/m1_detect.py`) ;
2. **Presidio** (`data/scripts/presidio_detector.py`) : noms de personnes, et en double sécurité e-mail, téléphone, IBAN, NIR, SIRET ;
3. le **modèle ML** de Data/IA (`data/modele_baseline.joblib`), **si l'option est activée** et que le fichier existe ;

puis fusionne les trois. On peut changer les règles ou le modèle sans toucher au proxy.

## Entrée

`texte` : une chaîne Python (`str`), le prompt en clair, déjà décodé par le proxy.

C'est au proxy de décoder (voir `docs/proxy-installation-windows.md`). Où se trouve le prompt dans chaque requête :

- `docs/captures-sites-ia.md` : captures des 5 IA (ChatGPT, Gemini, Mistral, Claude, Copilot), avec l'emplacement du prompt pour chacune ;
- `rules/sites_ia.yaml` (Aloïs) : la liste des sites d'IA couverts.

Si le prompt arrive en plusieurs morceaux, le proxy les concatène avant d'appeler `detect()`.

## Sortie

Une liste de dictionnaires, une entrée par donnée trouvée, triée par position. Liste vide = rien de sensible.

```json
{
  "regle": "iban",
  "libelle": "IBAN",
  "categorie": "finance",
  "priorite": "critique",
  "score": 0.95,
  "action": "bloquer",
  "motif": "iban",
  "debut": 10,
  "fin": 43,
  "extrait_masque": "FR76 **** **** **** **** **** 189",
  "source": "regle"
}
```

| Champ | Type | Sens |
|---|---|---|
| `regle` | str | id de la règle (`iban`…) ou du modèle (`ml.sante`…) |
| `libelle` | str | nom lisible pour le tableau de bord |
| `categorie` | str | `identite`, `finance`, `sante`, `secret_technique`, `donnees_clients` |
| `priorite` | str | `critique` > `haute` > `moyenne` > `basse` |
| `score` | float 0-1 | confiance |
| `action` | str | `bloquer`, `masquer` ou `alerter` |
| `motif` | str | motif reconnu, ou `modele` |
| `debut`, `fin` | int | position dans `texte` (sert à masquer) |
| `extrait_masque` | str | la donnée masquée, **jamais la valeur en clair** (RGPD) |
| `source` | str | `regle`, `presidio` ou `modele` (ajouté par `detection/detect.py`) |

## Détections du modèle

Le modèle classe le prompt entier, il ne pointe pas un mot précis :

| Champ | Valeur |
|---|---|
| `regle` | `ml.<categorie>` (ex. `ml.sante`) |
| `debut`, `fin` | `0`, `len(texte)` |
| `motif` | `modele` |
| `extrait_masque` | `""` |
| `action` | `alerter` (jamais `masquer`, sinon tout le prompt serait effacé) |
| `priorite` | selon la catégorie : santé et secret technique → critique, finance et identité → haute, données clients → moyenne (à valider avec Aloïs) |

Il ne signale rien sous un score de **0,6** (`SEUIL_MODELE`).

## Détections de Presidio

Presidio pointe une zone précise, comme les règles : `debut`, `fin` et `extrait_masque` sont remplis et peuvent être masqués.

| Entité Presidio | `regle` | Libellé, catégorie, priorité, action |
|---|---|---|
| `PERSON` | `presidio.personne` | « Nom de personne », `identite`, `moyenne`, **`alerter`** |
| `EMAIL_ADDRESS` | `presidio.email` | repris de la règle M1 `email` |
| `PHONE_NUMBER`, `FR_PHONE` | `presidio.telephone` | repris de la règle M1 `telephone` |
| `IBAN_CODE`, `FR_IBAN` | `presidio.iban` | repris de la règle M1 `iban` (donc `bloquer`) |
| `FR_NIR` | `presidio.nir` | repris de la règle M1 `nir` (donc `bloquer`) |
| `FR_SIRET` | `presidio.siret` | repris de la règle M1 `siret` |

`motif` contient le nom de l'entité Presidio (`PERSON`, `FR_IBAN`…).

- Presidio n'ajoute **que des zones que les règles n'ont pas déjà prises** : un IBAN trouvé par la règle n'apparaît qu'une fois.
- Il reprend la liste blanche des règles (`exceptions` de `rules/m1.yaml`) : l'IBAN d'exemple des docs ne déclenche pas non plus.
- Les noms contenant un chiffre, `_` ou du code, ceux qui ne commencent pas par une majuscule ou qui sont tout en capitales sont ignorés (« API_KEY », « hasher », « HT »).
- `LOCATION`, `ORGANIZATION`, `DATE_TIME`, `URL` sont écartés : surtout des fausses alertes.

**Réglage** : variable d'environnement `CYBERSENTINEL_PRESIDIO`.

| Valeur | Effet |
|---|---|
| `auto` (défaut) | actif si `presidio-analyzer`, `spacy` et `fr_core_news_lg` sont installés, sinon ignoré sans erreur |
| `1` | actif, avec un avertissement s'il n'est pas installé |
| `0` | désactivé : règles + modèle seulement |

Le premier appel charge spaCy (quelques secondes, environ 1 Go de mémoire). **Le proxy doit appeler `prechauffer()` au démarrage.** Pour comparer, `detect(texte, presidio=False)` ignore Presidio sur un appel.

**Coût :** entre 0,025 et 0,1 ms par caractère selon la charge du PC (5 à 24 ms pour 130 caractères, 50 à 220 ms pour 2 000). Voir `docs/choix-modele-metriques.md` § 7.2 et la piste « Presidio en arrière-plan ».

## Fusion règles + Presidio + modèle

- Toutes les détections des règles sont gardées.
- Une détection de Presidio est ajoutée si sa zone ne recouvre aucune détection des règles.
- Une détection du modèle est ajoutée **seulement si ni les règles ni Presidio n'ont trouvé la même catégorie**. Les règles sont plus précises, le modèle sert à attraper ce qu'elles ne voient pas (santé, noms, adresses).
- Option du modèle désactivée (défaut) ou pas de fichier `data/modele_baseline.joblib` : `detect()` fonctionne avec les règles et Presidio.

## Activer le modèle (option)

Le modèle est **désactivé par défaut** : sans rien changer, le proxy tourne avec les règles et Presidio, même si le fichier du modèle existe.

| Pour… | Comment |
|---|---|
| Tout le programme (proxy compris) | variable d'environnement `CYBERSENTINEL_MODELE=1` avant de lancer le programme |
| Un seul appel | `detect(texte, modele=True)` ou `detect(texte, modele=False)` |
| Changer le seuil sans toucher au code | `CYBERSENTINEL_SEUIL_MODELE=0.5` (défaut 0,6) |

```powershell
# PowerShell, pour la session en cours
$env:CYBERSENTINEL_MODELE = "1"
mitmweb --set http2=false -s proxy/cybersentinel.py
```

- Le fichier du modèle n'est pas sur GitHub (`*.joblib` est ignoré) : chacun le crée avec `python data/baseline.py` (scikit-learn et joblib, dans `data/requirements.txt`).
- Option activée mais fichier absent : `detect()` affiche un avertissement et continue sans le modèle. Il ne plante pas.
- `prechauffer()` ne charge le modèle que si l'option est activée. `modele_disponible()` dit s'il est chargé.
- Tests : `tests/test_option_modele.py`.

## Décision du proxy

1. Si au moins une entrée a `action = bloquer` → la requête ne part pas (réponse 403 + message).
2. Sinon, si une entrée a `action = masquer` → on remplace chaque zone par `extrait_masque` (`mask_text`), puis on envoie.
3. Sinon, si une entrée a `action = alerter` → on envoie tel quel.
4. Dans les cas 1 à 3 → on écrit un événement (format de `docs/format-evenement.md`, carte #39).

`action_finale(findings)` renvoie directement l'action à appliquer (`None` si rien trouvé).
`mask_text` ignore les détections du modèle : seules les zones précises des règles et de Presidio sont masquées.

## Exemple d'appel dans l'addon

```python
from detection.detect import detect, mask_text, action_finale

findings = detect(prompt)
action = action_finale(findings)

if action == "bloquer":
    ...  # 403 + message
elif action == "masquer":
    prompt = mask_text(prompt, findings)
    ...  # réécrire la requête avec le prompt masqué
if findings:
    ...  # écrire un événement par entrée (carte #39)
```

## Performances et tests

```bash
python detection/detect.py data/prompts_v1.csv            # règles + Presidio sur les 150 prompts
python detection/detect.py data/prompts_v1.csv --modele   # + le modèle
python data/scripts/evaluer_prompts.py                    # 5 métriques, avec et sans Presidio (cartes 26-27)
python data/baseline.py                                   # mesure honnête du modèle + réentraînement
python -m pytest                                          # tous les tests, dont tests/test_option_modele.py
```

Attention : `detect.py --modele` sur `prompts_v1.csv` donne des scores trop beaux, car le modèle final est entraîné sur `prompts_v2.csv`, qui contient ces 150 prompts. La mesure honnête est celle de `data/baseline.py`.

Baseline TF-IDF + régression logistique, testée sur les 150 prompts de `prompts_v1.csv` sans les avoir vus (détail : `docs/choix-modele-metriques.md`, § 8) :

| Mesure | Avant (150 prompts, séance 2) | Après (500 prompts, séance 3) |
|---|---|---|
| Rappel du modèle seul | 41 % | 89 % |
| Fausses alertes du modèle seul | 5 % (3 pièges sur 55) | 13 % (7 pièges sur 55) |
| Santé signalée | 4/18 | 14/18 |
| Règles M1 v2 + modèle, seuil 0,6 | — | rappel 80 %, fausses alertes 3 % |

## Réponses de Nolan au brouillon

- [x] Le format de sortie d'Aloïs convient pour le modèle (conventions ci-dessus).
- [x] On ajoute le champ `source`.
- [x] Une seule fonction `detect()` qui appelle règles puis modèle et fusionne. Le proxy importe `detection.detect`, jamais `m1_detect` directement.

## Points ouverts

- **Arno (proxy)** : `proxy/cybersentinel.py` traite toute détection dont `source` n'est pas `regle` comme une détection du modèle (`a_masquer()`, `mask_text(...)`, événement). Une détection `presidio` est donc écrite avec `regle = "modele"`, sans extrait, et **n'est pas masquée**. Il faut la traiter comme `regle` (zone précise), en gardant `source = "presidio"` dans l'événement. Pour l'étiquette de masquage, retirer le préfixe : `[EMAIL]` et non `[PRESIDIO.EMAIL]`, `[NOM]` pour `presidio.personne`. Ajouter aussi `prechauffer()` au démarrage du proxy.
- **Arno (proxy)** : décider si Presidio tourne avant l'envoi du prompt ou en arrière-plan (temps, § 7.2 de `docs/choix-modele-metriques.md`).

- **Arno** : requête chatgpt.com en mode connecté.
- **Aloïs** : valider la table catégorie → priorité du modèle.
- **Yarkin / Elias** : un événement par entrée ou un par prompt (carte #39).
