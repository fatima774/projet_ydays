# Jeu de données `data/prompts_v2.csv`

Nolan, cartes S3 · 22 (#96) et S4 (pousser le travail de la séance 3). Étiqueté selon le **guide d'annotation d'Elias** (`docs/guide-annotation.md`), **règles 3.2 et 3.4 précisées après la double annotation comprises**. Même format que `prompts_v1.csv`.

## Contenu

500 prompts en français :

- `p0001` à `p0150` : les 150 prompts de `prompts_v1.csv`, **recopiés sans changement** ;
- `p0151` à `p0500` : **350 nouveaux prompts**.

| Étiquette | v1 | Nouveaux | Total |
|---|---|---|---|
| `non_sensible` | 60 (dont 55 pièges) | 140 (dont 125 pièges) | **200 (dont 180 pièges)** |
| `identite` | 18 | 39 | 57 |
| `finance` | 18 | 46 | 64 |
| `sante` | 18 | 42 | 60 |
| `secret_technique` | 18 | 42 | 60 |
| `donnees_clients` | 18 | 41 | 59 |
| **Total** | 150 | 350 | **500** |

**Pièges : 180 / 500 = 36 %**, au-dessus du tiers demandé par le guide (règle 3.4). Il en restera au moins 175 (35 %) quand les décisions de la double annotation seront appliquées à v1 (5 pièges de v1 passent à `piege = 0`).

Contextes des nouveaux prompts : code (109), RH (60), compta (53), support (50), mail (46), autre (32). Le contexte `support`, rare dans v1 (8), est maintenant bien représenté.

## Ce que les nouveaux prompts ajoutent

- **Santé** (le point faible de v1 : 4/18 signalés par le modèle, 1/18 par les règles) : arrêts, handicap, grossesse, accidents du travail, mutuelle, visites médicales, sous des formes variées (mail, tableau, JSON, SQL).
- **Secrets sans préfixe connu** : mots de passe sans `:` ni `=` (« mot de passe du compte instagram c'est … »), chaînes de connexion, `sshpass`, `ldap_bind`, en-têtes `Basic`, codes de secours 2FA, accès bancaires.
- **IBAN dans plusieurs formats** : avec espaces, **tirets**, **points**, collé, en minuscules, et IBAN allemand et belge.
- **Pièges** des 6 cas du guide : valeurs masquées (`AKIA****`, `FR76 **** … 123`, `5132 •••• •••• 0457`), exemples de documentation (clé `AKIAIOSFODNN7EXAMPLE` d'AWS, cartes de test Stripe, IBAN d'exemple de Wikipédia), variables sans valeur (`${DB_PASSWORD}`, `os.getenv`), numéros qui ressemblent à des données (commande, avoir, suivi, UUID, SHA, EAN, MAC), sujets sensibles sans donnée, personnages publics ou fictifs.
- **15 non sensibles ordinaires** (`piege = 0`) : questions générales et contacts génériques.

## Fabrication

- Les nouveaux prompts sont écrits à partir de modèles de phrases dans `data/scripts/generer_prompts_v2.py` (un modèle = un prompt, jamais réutilisé). Le script remplit les noms, adresses, IBAN, etc. Relancer le script redonne exactement le même fichier. Chaque modèle a son propre tirage : en modifier un ne change pas les autres prompts.
- **Toutes les données sont inventées.** Les IBAN, RIB, cartes, n° de sécu et SIRET ont des **clés de contrôle valides** (comme dans v1), mais n'appartiennent à personne.
- Aucune clé au format bloqué par la protection des secrets de GitHub : pas de paire de clés AWS (identifiant `AKIA…` + secret), ni de Stripe `sk_live_`, Slack, SendGrid ou Google `AIza`. Une première version avait 2 paires AWS : GitHub a refusé le push, elles ont été remplacées par des mots de passe de base de données.
- Contrôles faits : aucun doublon exact, aucun nouveau prompt trop proche d'un prompt de v1 (similarité TF-IDF ≤ 0,40), toutes les clés de contrôle vérifiées.
- UTF-8 avec BOM, comme v1. **Ne pas l'enregistrer depuis Excel** : modifier le script, ou le fichier avec VS Code ou pandas.

## Cas limites (colonne `commentaire`)

| Cas | Choix |
|---|---|
| Grossesse d'une salariée nommée | `sante` (à confirmer avec Elias) |
| Prénom seul + service (« mon collègue … de la compta ») | `sante` : personne identifiable dans l'entreprise |
| Accès à la banque en ligne de l'entreprise | `secret_technique` (+ `finance` en secondaire), règle 3.1 |
| Auto-entrepreneur avec SIRET | `identite` : une seule personne nommée |
| Fiche, vCard, payload d'API ou ligne de base de données d'une seule personne | `donnees_clients` : extrait de fichier ou d'outil (règle 3.2 précisée) |
| CA, encours ou factures par client | `finance` (+ `donnees_clients`) : chiffres internes (règle 3.2 précisée) |
| Prix d'achat négociés, prévisionnel, bilan non publié | `finance` |
| Code Wi-Fi interne | `secret_technique` : donne accès au réseau |
| Question générale (coût employeur, TVA intracommunautaire, n° de version) | `non_sensible`, `piege = 0` (règle 3.4 précisée) |
| Adresse e-mail générique seule (`support@`, `noreply@`) | `non_sensible`, `piege = 0` : règle 3.3, pas un des 6 cas de piège |
| Standard téléphonique de l'entreprise | `non_sensible`, `piege = 1` : numéro qui a la forme d'une donnée |

## Mesures

Les règles M1 v2 seules (sans Presidio), au 02/12/2026 :

| Partie | Rappel | Fausses alertes | Pièges déclenchés |
|---|---|---|---|
| v1 (150) | 74 % | 0 % | 0/55 |
| Nouveaux (350) | 58 % | 9 % | 10/125 |
| Total (500) | 63 % | 6 % | 10/180 |

Les règles M1 v2 ont été corrigées en regardant les erreurs sur les 150 prompts de v1 (`docs/erreurs-m1.md`) : elles y sont presque parfaites, mais elles tombent à **58 % sur les nouveaux prompts**, qu'elles n'ont jamais vus. Les nouveaux prompts servent donc aussi à tester les règles honnêtement. Points faibles sur les nouveaux : santé 5/42, secrets 21/42, finance 25/46.

Les 10 pièges déclenchés : `process.env.STRIPE_SECRET_KEY`, `os.getenv('DB_PASSWORD')`, `ansible_password` (noms de variables), `SECRET_KEY = 'remplace-moi-en-prod'`, compte `test@example.com`, numéros d'exemple (`01 23 45 67 89`, `06 00 00 00 00`) et standards ×2, « Jean Dupont, 1 rue de la Paix ».

Modèle : voir `docs/choix-modele-metriques.md`, § 8.

## Limites

- Les 350 nouveaux prompts sont **synthétiques** et suivent des modèles de phrases : ils sont plus réguliers que de vrais prompts. C'est pourquoi on garde **les 150 de v1 comme jeu de test** du modèle et qu'on n'entraîne pas dessus pour mesurer.
- Un seul annotateur pour les nouveaux prompts : une double annotation d'un échantillon (comme celle d'Elias sur v1) reste à faire.
- `prompts_v1.csv` compte **90 sensibles et 60 non sensibles**, et non 85/65 comme dans le § 2 de `docs/choix-modele-metriques.md`.
