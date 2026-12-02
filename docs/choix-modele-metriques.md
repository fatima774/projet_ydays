# Choix du modèle et métriques

**Projet :** CyberSentinel
**Responsable :** Imad
**Date :** 12/11/2026 · **mise à jour :** 02/12/2026 (cartes 25, 26, 27 : § 7)
**Détails et calculs :** `data/presidio_test.ipynb` · analyse du dataset public : `docs/analyse-dataset-ai4privacy.md`

---

## Résumé

- **Presidio seul ne suffit pas.** Sur les 150 prompts de l'équipe, il signale 94 % des prompts sensibles, mais aussi **40 % des prompts non sensibles**. Il ne voit ni les cartes bancaires, ni le n° de sécu, ni aucun secret technique.
- **Les règles M1 d'Aloïs seules ne suffisent pas non plus.** Elles se trompent rarement (8 % de fausses alertes), mais ne voient aucun nom de personne (rappel 60 %).
- **Choix :** un `detect()` en trois étages : **règles M1**, puis **Presidio limité aux noms de personnes**, puis un **classifieur de prompt**.
- **Métriques fixées :** rappel ≥ 90 %, rappel sur les données critiques ≥ 95 %, fausses alertes ≤ 10 %, temps de réponse ≤ 50 ms (p95).
- **Au 12/11, règles + Presidio :** rappel 88 %, rappel critique 72 %, fausses alertes 17 %, 8,3 ms (p95). Les objectifs ne sont pas encore atteints : il faut améliorer les règles sur les secrets et ajouter le classifieur.
- **Au 02/12 (§ 7), règles M1 v2 + Presidio branché dans `detect()` :** rappel **98 %**, rappel critique **97 %**, fausses alertes **7 %**. Les 4 objectifs de détection sont atteints. **Le temps reste le point à surveiller** : 9 à 47 ms (p95) sur les 150 prompts selon la charge du PC, et Presidio dépasse 50 ms dès 2 000 caractères (500 si le PC est chargé).

---

## 1. Les métriques retenues

On mesure **par prompt** : c'est ce que vit l'utilisateur (son prompt part, ou il est bloqué ou masqué).

| Métrique | Définition | Objectif |
|---|---|---|
| **Rappel** *(prioritaire)* | Part des prompts sensibles qui déclenchent une alerte | **≥ 90 %** |
| **Rappel critique** | Part des IBAN, cartes, n° de sécu, clés/tokens et mots de passe **trouvés eux-mêmes** | **≥ 95 %** |
| **Taux de fausses alertes** | Part des prompts non sensibles qui déclenchent une alerte | **≤ 10 %** |
| Taux de fausses alertes sur pièges | Idem, sur les prompts piégeux du guide d'annotation | ≤ 20 % |
| **Temps de réponse** | Durée de `detect()` par prompt, 95ᵉ centile | **≤ 50 ms** |
| Précision par donnée *(suivi)* | Part des détections qui tombent sur une vraie donnée (dataset AI4Privacy) | ≥ 85 % |

**Pourquoi le rappel passe en premier :** une fuite ratée est irréversible. Une fausse alerte coûte seulement un prompt à reformuler.

**Pourquoi on limite quand même les fausses alertes :** au-delà d'un prompt légitime sur dix bloqué, les salariés contournent l'outil.

**Pourquoi « rappel critique » en plus du rappel :** un prompt peut être signalé pour une autre raison (un nom) alors que l'IBAN qu'il contient n'est pas trouvé. Dans ce cas, le proxy ne peut pas masquer l'IBAN.

**Attention :** taux de fausses alertes ≠ 100 % − précision. La précision de 90 % de Presidio sur AI4Privacy se calcule par donnée, sur des textes qui contiennent tous des données. Le taux de fausses alertes se calcule sur des prompts qui n'en contiennent pas.

**Jeu de test de référence :** `data/prompts_v1.csv` (Nolan) : 150 prompts, dont 85 sensibles et 65 non sensibles (55 pièges), étiquetés avec le guide d'Elias. AI4Privacy reste un jeu de contrôle pour les noms, adresses et e-mails.

## 2. Résultats sur les 150 prompts

| Détecteur | Rappel | Rappel critique | Fausses alertes | Fausses alertes (pièges) | Temps p95 |
|---|---|---|---|---|---|
| Presidio natif | 94 % ✅ | 30 % ❌ | 40 % ❌ | 45 % ❌ | 11,5 ms ✅ |
| Règles M1 (Aloïs) | 60 % ❌ | 72 % ❌ | 8 % ✅ | 9 % ✅ | 0,1 ms ✅ |
| **Règles M1 + Presidio (noms, e-mail, tél., IBAN)** | **88 %** ❌ | **72 %** ❌ | **17 %** ❌ | **20 %** ✅ | **8,3 ms** ✅ |
| *Objectif* | *≥ 90 %* | *≥ 95 %* | *≤ 10 %* | *≤ 20 %* | *≤ 50 ms* |

### Test détaillé sur 20 prompts (12 sensibles, 8 pièges)

| | Presidio | Règles M1 | Règles + Presidio |
|---|---|---|---|
| Prompts sensibles signalés | 11 / 12 | 8 / 12 | 10 / 12 |
| Prompts où toutes les données sont trouvées | 3 / 12 | 5 / 12 | 6 / 12 |
| Fausses alertes sur les pièges | 7 / 8 | 2 / 8 | 6 / 8 |

**Presidio trouve :** noms, e-mails, téléphones français, IBAN, dates de naissance.
**Presidio rate :** cartes bancaires (pas de détecteur en français), n° de sécu, SIRET, toutes les clés et tous les mots de passe, la santé et les salaires.
**Presidio se trompe sur :** « Victor Hugo », « Paul », « API_KEY », une empreinte SHA-256 (pris pour des personnes), « France », « Traduis », « Dockerfile » (pris pour des lieux), « TVA », « HT », « MFA » (pris pour des organisations).

## 3. Règles ou modèle : qui détecte quoi

| Donnée | Presidio | Règles M1 | Qui s'en charge |
|---|---|---|---|
| IBAN, carte bancaire, n° de sécu, SIRET | IBAN seulement | ✅ 100 % | **Règles** (formats fixes avec clé de contrôle) |
| Téléphone, e-mail | ✅ 100 % | ✅ 100 % | **Règles** (plus rapides, aussi fiables) |
| Clés API à préfixe connu (`sk-`, `AKIA`, `ghp_`), JWT, clés privées | ❌ | ✅ | **Règles** |
| Mots de passe, jetons `Bearer`, secrets Azure, webhooks | ❌ | 0 à 50 % | **Règles, à améliorer** (voir § 5) |
| Passeport, carte d'identité, permis, immatriculation | ❌ | ❌ | **Règles à ajouter** |
| Noms de personnes | ✅ 98 % | ❌ | **Modèle NER** (Presidio / spaCy `fr_core_news_lg`) |
| Adresses, dates de naissance | ✅ 100 % | ❌ | **Modèle NER**, mais trop de fausses alertes sur les lieux : à filtrer |
| Santé, salaire, dettes, données commerciales | ❌ | ❌ | **Classifieur de prompt** : ce n'est pas un format |
| « Ce nom est-il lié à une donnée personnelle ? » | ❌ | ❌ | **Classifieur de prompt** |

## 4. Le choix

Une seule fonction `detect(texte)`, au format de `docs/interface-detect.md`, qui enchaîne trois étages :

```
prompt ──► 1. Règles M1 (Aloïs)          formats fixes : IBAN, carte, NIR, SIRET, tél., e-mail, clés, mots de passe
       ──► 2. Presidio / spaCy (NER)     noms de personnes (+ e-mail, tél., IBAN en double sécurité)
       ──► 3. Classifieur de prompt      les 6 étiquettes d'Elias : santé, finance, données clients…
                                         décide aussi si un nom seul est sensible ou non
```

1. **Règles M1** : déjà prêtes, < 1 ms, très peu de fausses alertes. Elles gardent la main pour bloquer ou masquer les données critiques.
2. **Presidio, limité à `PERSON`, `EMAIL_ADDRESS`, `PHONE_NUMBER`, `IBAN_CODE`.** On écarte `LOCATION`, `ORGANIZATION`, `URL`, `DATE_TIME` : ils créent surtout des fausses alertes. Coût : 5 à 8 ms par prompt.
3. **Classifieur de prompt** : on commence par la baseline TF-IDF + régression logistique prévue par Nolan, entraînée sur `prompts_v1.csv`. On ne passe à un modèle plus lourd (CamemBERT, Hugging Face) que si la baseline n'atteint pas les objectifs. Ce n'est pas mesuré ici : il faut d'abord plus de prompts (≥ 500).

Chaque détection porte un champ `source` (`regle` ou `modele`), comme proposé dans `docs/interface-detect.md`.

## 5. Prochaines étapes

| # | Action | Pour qui | Gain attendu |
|---|---|---|---|
| 1 | Règle `mot_de_passe` : accepter « mot de passe Tigre33$ » sans `:` ni `=`, et les mots de passe dans le code (`login('admin', '…')`, `postgresql://user:…@`) | Aloïs | rappel critique (7 mots de passe ratés sur 8) |
| 2 | Règle « chaîne à forte entropie près d'un mot-clé » (`secret`, `token`, `key`, `Bearer`), avec la validation `entropie` qui existe déjà | Aloïs | jetons `Bearer`, secrets Azure, SendGrid, webhooks |
| 3 | Liste blanche des valeurs de test publiques (carte Stripe `4242…`, JWT de jwt.io, IBAN de documentation, `@example.com`) | Aloïs, Imad | fausses alertes |
| 4 | Règles passeport, carte d'identité, permis, immatriculation | Aloïs | rappel identité |
| 5 | Baseline TF-IDF + régression logistique sur les 6 étiquettes | Nolan, Imad | santé, salaires, noms isolés |
| 6 | Agrandir le jeu de prompts (≥ 500, en gardant ⅓ de pièges) et garder 20 % de côté pour le test final | Nolan, Elias | métriques fiables |
| 7 | Relancer `data/presidio_test.ipynb` après chaque changement et suivre les 5 métriques | Imad | suivi |

**Remarque sur le jeu de prompts :** la clé `sk_live_FAKE_…` (prompt 112) contient `FAKE_` pour ne pas être bloquée par GitHub. La règle Stripe ne la reconnaît donc pas. Ce n'est pas un défaut de la règle.

## 6. Limites de cette évaluation

- 150 prompts, c'est peu : un prompt représente environ 1,2 point de rappel. Les chiffres donnent une tendance, pas une mesure précise.
- Les prompts ont été écrits par l'équipe, qui connaît les règles. Il faudra un jeu écrit par d'autres personnes pour le test final.
- Le temps est mesuré sur un PC portable, sans le proxy. Le budget complet (proxy + détection) reste à mesurer avec Arno.
- Les règles M1 testées sont celles de la branche `cyber` au 12/11/2026 (commit `1761758`).

## 7. Mesures du 02/12/2026 : règles M1 v2 + Presidio dans `detect()` (cartes 25, 26, 27)

**Ce qui a changé depuis le § 2 :**

- Règles M1 v2 d'Aloïs (branche `cyber`, `docs/erreurs-m1.md`) : mots de passe, `Bearer`, secrets, pièces d'identité, adresses, dates de naissance, liste blanche des exemples publics.
- **Carte 25 :** 4 reconnaisseurs Presidio français dans `data/scripts/presidio_detector.py`, chacun avec sa clé de contrôle : `FR_IBAN` (modulo 97, avec espaces, tirets ou points), `FR_NIR` (clé, Corse 2A/2B), `FR_SIRET` (Luhn, règle La Poste), `FR_PHONE` (`06…`, `+33…`, `0033…`, `+33(0)…`). Tests : `python -m pytest data/tests/test_presidio_fr.py`, **39/39 OK**.
- **Presidio est branché dans `detection/detect.py`** comme 2ᵉ étage (voir `docs/detect.md`) : noms de personnes, plus e-mail, téléphone, IBAN, NIR et SIRET en double sécurité. Il n'ajoute que des zones que les règles n'ont pas déjà prises, et reprend la liste blanche des règles.

**Relancer les mesures :**

```bash
python data/scripts/evaluer_prompts.py --repetitions 3   # 150 prompts : 5 métriques, 4 configurations
python data/scripts/evaluer_presidio.py                  # AI4Privacy, avec reconnaisseurs FR
python data/scripts/evaluer_presidio.py --natif          # AI4Privacy, Presidio natif
```

Le rappel critique a besoin du type de chaque donnée dans chaque prompt. Le CSV actuel de Nolan n'a plus cette colonne : elle est reprise de la première version du fichier (commit `d94b0ff`) dans `data/types_donnees_v1.csv`. 13 prompts réécrits depuis ont été annotés par Imad. Aucun ne contient de donnée critique. **À relire par Nolan.**

### 7.1 Avant / après sur les 150 prompts (carte 26)

90 sensibles, 60 non sensibles dont 55 pièges, 39 données critiques.

| Détecteur | Rappel | Rappel critique | Fausses alertes | Fausses alertes (pièges) |
|---|---|---|---|---|
| *12/11 : Règles M1 v1 + Presidio (§ 2)* | *88 %* ❌ | *72 %* ❌ | *17 %* ❌ | *20 %* ✅ |
| Presidio natif seul | 93 % ✅ | 26 % ❌ | 42 % ❌ | 45 % ❌ |
| Règles M1 v2 seules | 74 % ❌ | 97 % ✅ | 0 % ✅ | 0 % ✅ |
| Règles M1 v2 + Presidio natif | 98 % ✅ | 97 % ✅ | 7 % ✅ | 7 % ✅ |
| **Règles M1 v2 + Presidio FR** (`detect()` actuel) | **98 %** ✅ | **97 %** ✅ | **7 %** ✅ | **7 %** ✅ |
| *Objectif* | *≥ 90 %* | *≥ 95 %* | *≤ 10 %* | *≤ 20 %* |

**Ce qui a fait monter les chiffres :**

- **Rappel critique, de 72 % à 97 % : les règles M1 v2.** Les données critiques ratées étaient des mots de passe et des secrets, pas des IBAN ou des NIR. Les règles trouvaient déjà ces derniers à 100 %.
- **Rappel, de 74 % à 98 % : Presidio sur les noms.** Il rattrape 21 prompts que les règles ne voient pas, dont 16 prompts « santé » sur 18 (« Clément Fabre après son burn-out ») et les listes de clients.
- **Les reconnaisseurs FR ne changent rien sur ce jeu** : les règles M1 v2 trouvent déjà tous les IBAN, NIR, SIRET et téléphones. Ils servent de double sécurité si une règle est modifiée ou désactivée.
- **Fausses alertes, de 17 % à 7 %** : les règles M1 v2 et leur liste blanche, et le filtre sur les noms (un nom doit commencer par une majuscule et ne contenir ni chiffre ni `_` : « hasher », « API_KEY » et les empreintes SHA-256 ne sont plus pris pour des personnes).

**Ce qui reste :**

| Type | Prompts | Piste |
|---|---|---|
| Fausses alertes : vrais noms dans un contexte non sensible | p0049 « Léa, Tom », p0103 « Mme Martin », p0136 « Paul », p0145 « Victor Hugo » | Classifieur de prompt : un nom seul n'est pas sensible. Ces détections sont en `alerter`, jamais `bloquer`. |
| Raté : santé sans nom | p0027 (« mon IRM pour ma sclérose en plaques ») | Classifieur de prompt |
| Raté : mot de passe sans mot-clé | p0120 `ftp.login('backup_admin', 'Garonne2024$')` | Règle d'Aloïs (piste dans `docs/erreurs-m1.md`) |
| Santé, salaires, soldes trouvés grâce au nom, pas à la donnée | 16 prompts santé, 3 salaires | Classifieur : l'alerte se déclenche, mais pour la mauvaise raison (« nom » au lieu de « santé ») |

**Attention :** les règles M1 v2 ont été corrigées en regardant ces 150 prompts, donc ces chiffres sont optimistes. Il faut un jeu `prompts_v2.csv` que personne n'a regardé (§ 5, étape 6).

**Sur AI4Privacy** (1 000 textes, contrôle) : rappel 53,3 % → 53,5 %, précision 90,0 % → 90,1 %. Les numéros d'AI4Privacy sont générés au hasard, sans clé de contrôle valide : les reconnaisseurs FR les rejettent, comme prévu. Résultats : `data/resultats/ai4privacy_par_label_fr.csv`.

### 7.2 Temps de réponse de `detect()` (carte 27)

PC portable, Presidio et spaCy déjà chargés (`prechauffer()`), meilleur de 3 mesures par prompt. Deux séries le même jour : **PC au repos** et **PC chargé** (autres programmes ouverts, ou sur batterie). L'écart est d'un facteur 3 à 5 : il faudra mesurer sur le PC de test.

| Sur les 150 prompts | Moyenne | Médiane | p95 | Objectif p95 ≤ 50 ms |
|---|---|---|---|---|
| `detect()` sans Presidio (règles seules) | 0,1 ms | 0,1 ms | 0,1 à 0,6 ms | ✅ |
| `detect()` avec Presidio FR, PC au repos | 5,3 ms | 4,8 ms | 8,7 ms | ✅ |
| `detect()` avec Presidio FR, PC chargé | 24,7 ms | 20,9 ms | 46,5 ms | ✅ de justesse |

**Le temps dépend de la longueur du prompt.** Les 150 prompts sont courts (128 caractères en moyenne, 309 au maximum). Un prompt réel (code ou document collé) est souvent plus long. Médiane de 5 mesures :

| Longueur du prompt | Règles seules | Règles + Presidio, PC au repos | Règles + Presidio, PC chargé |
|---|---|---|---|
| 130 caractères | 0,1 à 0,4 ms | 5 à 8 ms ✅ | 24 ms ✅ |
| 500 caractères | 0,4 à 1,1 ms | 14 à 20 ms ✅ | 56 ms ❌ |
| 1 000 caractères | 0,7 à 2,8 ms | 27 à 32 ms ✅ | 103 ms ❌ |
| 2 000 caractères | 1,5 à 6,5 ms | 51 à 52 ms ❌ | 220 ms ❌ |
| 4 000 caractères | 3,1 à 11,7 ms | 99 à 100 ms ❌ | 407 ms ❌ |

Presidio coûte entre **0,025 ms par caractère** (PC au repos) et **0,1 ms** (PC chargé), presque entièrement à cause du modèle spaCy. Le chargement au démarrage prend aussi plusieurs secondes et environ 1 Go de mémoire. Les règles restent sous 12 ms même à 4 000 caractères.

**Pistes, à décider avec Arno (proxy) :**

1. **Presidio en arrière-plan (recommandé).** Toutes les détections de Presidio qui ne doublent pas une règle sont des noms de personnes, en `alerter`. Le proxy peut donc envoyer le prompt dès que les règles ont répondu (moins de 12 ms même à 4 000 caractères), et lancer Presidio en parallèle pour écrire l'alerte. Le délai ressenti par l'utilisateur reste celui des règles.
2. **Limiter Presidio aux N premiers caractères** (par exemple 1 000). Simple, mais un nom placé plus loin est raté.
3. **Un modèle spaCy plus léger** (`fr_core_news_sm` ou `md`) : à mesurer, au prix de quelques noms ratés.
4. Désactiver Presidio sur le PC de test (`CYBERSENTINEL_PRESIDIO=0`) : retour aux règles seules (rappel 74 %).

**À mesurer avec Arno :** le temps complet proxy + `detect()` sur le PC de test, avec de vrais prompts longs.

## 8. Baseline TF-IDF : avant / après le jeu de 500 prompts (carte S3 · 23)

Nolan, 02/12/2026 (#97). Même modèle qu'en séance 2 (TF-IDF mots + caractères, régression logistique) : **seules les données changent**. Calculs : `python data/baseline.py`. Résultats : `data/resultats/baseline_avant_apres.csv`. Jeu de données : `docs/prompts_v2.md`.

Le modèle n'est jamais noté sur un prompt qu'il a vu. Les 150 prompts de `prompts_v1.csv` restent le **jeu de test de référence** : pour la mesure « après », le modèle est entraîné **sur les 350 nouveaux prompts seulement**, puis testé sur les 150.

### 8.1 Le modèle seul

| Mesure | Rappel | Fausses alertes | Pièges déclenchés | Santé signalée |
|---|---|---|---|---|
| Avant : 150 prompts, validation croisée | 41 % | 5 % | 3/55 | 4/18 |
| **Après : entraîné sur les 350 nouveaux, testé sur les 150** | **89 %** | 13 % | 7/55 | 14/18 |
| Après : validation croisée sur les 500 | 81 % | 9 % | 17/180 | 44/60 |

**Rappel du modèle sur les 150 : 41 % → 89 %.** Par catégorie (prompts signalés, sur 18) : identité 10 → 18, finance 7 → 14, santé 4 → 14, secrets 5 → 16, données clients 11 → 18.

### 8.2 Dans `detect()` : règles M1 v2 + modèle, sur les 150 (sans Presidio)

| Détecteur | Rappel | Fausses alertes | Pièges déclenchés | Santé |
|---|---|---|---|---|
| Règles M1 v2 seules | 74 % | 0 % | 0/55 | 1/18 |
| Règles + modèle, seuil 0,6 (réglage actuel) | 80 % | 3 % | 2/55 | 4/18 |
| Règles + modèle, seuil 0,5 | 83 % | 7 % | 4/55 | 7/18 |
| *Objectif* | *≥ 90 %* | *≤ 10 %* | *≤ 11/55 (20 %)* | |

Temps du modèle : environ 1,5 ms par prompt en moyenne.

### 8.3 À retenir

- Avec 500 prompts, la baseline devient utile : le modèle seul trouve plus de prompts sensibles que les règles (89 % contre 74 %), surtout la santé, que les règles ne voient presque pas.
- Dans `detect()`, au **seuil 0,6** : +6 points de rappel pour 3 % de fausses alertes. Au **seuil 0,5** : +9 points pour 7 %, toujours sous l'objectif de 10 %. Le choix du seuil est à faire avec Imad, en ajoutant Presidio à la mesure (`data/scripts/evaluer_prompts.py`). Le seuil se change sans toucher au code (`CYBERSENTINEL_SEUIL_MODELE`, voir `docs/detect.md`).
- Les règles M1 v2 font 74 % sur les 150 de v1, sur lesquels elles ont été corrigées, mais **58 % sur les 350 nouveaux prompts** (`docs/prompts_v2.md`). Les chiffres sur les 150 sont donc optimistes pour les règles.
- Le modèle n'est pas actif dans le proxy : l'option est **désactivée par défaut** (`CYBERSENTINEL_MODELE=1` pour l'activer).
- Limites : les 350 nouveaux prompts sont synthétiques (modèles de phrases) ; sur 150 prompts de test, un prompt vaut environ 1,1 point de rappel. Les valeurs inventées (noms, IBAN…) jouent aussi : d'une version du fichier à l'autre, le rappel du modèle seul a varié entre 84 % et 89 %. Il faut donc lire ces chiffres à ± 4 points près.
