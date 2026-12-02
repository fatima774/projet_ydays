# Erreurs des règles M1 sur les 150 prompts

**Carte :** S3 · 09 (#83) · **Auteurs :** Aloïs, Imad · **Jeu :** `data/prompts_v1.csv` (150 prompts étiquetés par Nolan : 90 sensibles, 60 non sensibles dont 55 pièges)

Pour relancer l'analyse après une modification des règles :

```bash
python rules/evaluer_m1.py            # ratés et fausses alertes, par étiquette
python detection/detect.py data/prompts_v1.csv   # même chose vue par detect() (règles + modèle)
```

Un prompt compte comme **trouvé** si au moins une règle déclenche, quelle qu'elle soit.

## Résultat

| | Avant (règles du 12/11) | Après (séance 3) |
| --- | --- | --- |
| Rappel (sensibles trouvés) | 50/90 (56 %) | **67/90 (74 %)** |
| Fausses alertes | 5/60 | **0/60** |
| Exemples de test (`--test`) | 49 | **104**, tous OK |
| Règles | 8 | 11 |

| Étiquette | Avant | Après | Ce qui reste |
| --- | --- | --- | --- |
| `secret_technique` | 6/18 | **17/18** | 1 mot de passe sans mot-clé |
| `identite` | 12/18 | **18/18** | — |
| `donnees_clients` | 16/18 | 16/18 | 2 listes de clients sans e-mail ni téléphone |
| `finance` | 15/18 | 15/18 | 3 salaires |
| `sante` | 1/18 | 1/18 | 17 textes libres sur la santé |

Aucun prompt qui était trouvé avant ne l'est plus après.

## Ce qui a été corrigé

### Ratés devenus détectés (17 prompts)

| Type | Prompts | Correction dans `rules/m1.yaml` |
| --- | --- | --- |
| Mot de passe sans « : » | p0050, p0058, p0118, p0124, p0135 | `mot_de_passe` : le séparateur devient facultatif (un espace suffit), jusqu'à 4 mots entre le mot-clé et la valeur, la valeur doit contenir une lettre **et** un chiffre ou un symbole |
| Mot de passe dans une URL | p0142 | nouveau motif `url_identifiants` (`postgresql://admin:…@hôte`) |
| Jeton `Bearer` | p0023 | nouveau motif `bearer` dans `cle_api` |
| Secret dans une config | p0054 | nouveau motif `secret_assigne` (`client_secret = "…"`, `API_KEY=…`) |
| Clé Stripe / SendGrid | p0112 | motif Stripe corrigé (`sk_live_FAKE_…`), nouveau motif `sendgrid` |
| URL de webhook | p0067 | nouveau motif `webhook` (Slack, Discord) |
| Clé de licence | p0007 | nouveau motif `cle_licence` (`XXXXX-XXXXX-XXXXX-XXXXX-XXXXX`) |
| Pièce d'identité | p0047, p0070, p0127 | nouvelle règle `piece_identite` (passeport, CNI, permis + n°, plaque AB-123-CD) |
| Adresse postale | p0069, p0114, p0119 | nouvelle règle `adresse_postale` (n° + voie + code postal + ville) |
| Date de naissance | p0114, p0119 | nouvelle règle `date_naissance` (« né le 12/12/1990 ») |

### Fausses alertes supprimées (5 prompts)

Le guide d'annotation classe les **exemples publics de documentation** en `non_sensible`. Les règles ont maintenant une liste d'`exceptions` :

| Prompt | Fausse alerte | Correction |
| --- | --- | --- |
| p0012 | carte de test Stripe `4242 4242 4242 4242` | `exceptions` de `carte_bancaire` : cartes de test publiques |
| p0148 | IBAN d'exemple `FR76 3000 6000 0112 3456 7890 189` | `exceptions` de `iban` : IBAN d'exemple des docs |
| p0038 | JWT d'exemple de jwt.io | `exceptions` de `cle_api` |
| p0028 | `support@example.com` | `exceptions_motif` de `email` : domaines réservés (RFC 2606) |
| p0106 | `password = input("Mot de passe : ")` | la valeur ne peut plus contenir de parenthèse |

Deux fausses alertes apparues pendant les corrections ont aussi été réglées et ajoutées aux tests : `<input type="password" name="mdp" placeholder="…">` (p0091) et `postgresql://user:password@localhost` (p0117).

**Conséquence pour la démo :** les numéros de test publics (`4111…`, `4242…`, `FR76 3000 6000…`) ne déclenchent plus. Utiliser les numéros générés des exemples de `rules/m1.yaml`, par exemple l'IBAN `FR78 1009 6180 0409 4909 3295 718`. Les guides (`docs/proxy-installation-windows.md`, `docs/architecture.md`, `docs/guide-annotation.md`) ont été mis à jour.

## Ce qui reste raté (23 prompts) et pistes

### `sante` : 17 ratés → **modèle**

p0009, p0027, p0030, p0032, p0035, p0039, p0043, p0044, p0066, p0080, p0094, p0107, p0116, p0134, p0139, p0140, p0147.

Ce sont des phrases en texte libre : « en arrêt pour dépression », « séropositive », « 50 mg de sertraline », « enceinte de 5 mois ». Il n'y a pas de numéro à reconnaître.

- **Pas de règle regex** : une liste de mots (« cancer », « diabète »…) déclencherait sur « assurance cancer » ou « recette pour diabétiques » (pièges du jeu).
- **Piste :** c'est le cas d'usage principal du classifieur (Imad, Nolan). La baseline TF-IDF doit être évaluée **sur ces 18 prompts en priorité**.
- **Piste intermédiaire** (à tester avec Imad) : un mot de santé **et** un nom de personne dans le même prompt → `alerter` seulement, jamais `bloquer`.

### `finance` : 3 ratés (salaires) → **modèle**, ou règle à tester

p0021 (« 2 680 € brut par mois »), p0031 (« passe de 32 000 € à 35 500 € brut annuel »), p0144 (« il est à 2 100 € net »).

- **Piste règle :** montant en € suivi de « brut / net » + un nom propre → `alerter`. À tester contre les pièges du jeu (grilles de salaire publiques, SMIC).

### `donnees_clients` : 2 ratés → **modèle**

p0014 (liste nom + adresse **sans code postal**), p0149 (export de clients débiteurs avec montants).

- La règle `adresse_postale` exige le code postal, pour éviter les fausses alertes sur « rue Sainte-Catherine ».
- **Piste :** détecter une **structure de liste** (plusieurs lignes `nom, …` ou `nom montant €`), plutôt du ressort du modèle.

### `secret_technique` : 1 raté → **modèle**

p0120 : `ftp.login('backup_admin', 'Garonne2024$')`. Pas de mot-clé « mot de passe ».

- **Piste règle :** deuxième argument chaîne d'un appel `login(…)` / `connect(…)`, à tester sur du code non sensible avant de l'ajouter.

## Limites de cette évaluation

- **Les règles ont été corrigées en regardant ces 150 prompts** : le 74 % est donc optimiste. Pour une mesure honnête, il faudra un deuxième jeu (`prompts_v2.csv`) que personne n'a regardé en écrivant les règles.
- Un prompt est « trouvé » dès qu'une règle déclenche, même si la règle ne correspond pas à l'étiquette (par exemple un prompt `sante` trouvé grâce à un e-mail). C'est ce qui compte pour la protection, mais pas pour l'explication de l'alerte.
- Les formats variés (tirets, points, minuscules) sont testés dans `rules/m1.yaml`, mais le jeu v1 en contient peu.
