# Compte rendu, séance 3 (2 décembre 2026)

Rédigé par Elias (carte S3 · 31, #105), d'après l'état des branches `main`, `cyber`, `dev` et du Kanban GitHub **en fin de séance (16 h)**. Les lignes marquées « à confirmer » n'ont pas pu être vérifiées sur GitHub.

## Objectif de la journée

Un faux IBAN tapé dans ChatGPT apparaît dans la base, même si l'écran est encore brut (fixé à la fin de la séance 2).

## En bref

**L'objectif est atteint, et dépassé.** La chaîne marche de bout en bout : un prompt tapé dans ChatGPT passe par le proxy, `detect()` trouve la donnée, l'événement part à l'API, s'enregistre dans MySQL et s'affiche dans la page des alertes et dans le nouvel écran de détail (#78). En plus de l'objectif, le proxy **masque vraiment** la donnée avant l'envoi à ChatGPT (#79), et le masquage marche aussi sur Mistral, Claude, Gemini et Copilot (PR #125). Un script installe l'agent sur un poste Windows (#114). Tout est dans `main` depuis la PR #129. Côté tableau de bord, on peut maintenant changer le statut d'une alerte et l'écran Statistiques existe (PR #130). M2 a ses exemples et son script de vérification. Côté détection, règles M1 v2 + Presidio atteignent les objectifs de rappel et de fausses alertes.

Deux points restent à corriger : **aucune des 19 PR fusionnées aujourd'hui n'a été relue**, et la revue faite après coup de la PR #129 a trouvé un nom de personne stocké en clair dans les extraits (voir « Points à vérifier »).

## Présents / absents

| Membre | Présent | Remarque |
| --- | --- | --- |
| Elias | ✅ | Pilotage, Kanban, cartes #103 à #108 (PR #132) |
| Imad | ✅ | Couche Presidio dans `detect()` (PR #126) |
| Nolan | ✅ | Cartes #96 à #98 fermées, mais fichiers introuvables (voir « Points à vérifier ») |
| Arno | ✅ | Envoi à l'API, masquage, renvoi des événements |
| Aloïs | ✅ | Règles M1 v2, analyse des erreurs |
| Kiliann | ✅ | Exemples et script M2 |
| Yarkin | à confirmer | Son travail (`GET /stats`, écran Statistiques) est arrivé dans `main` par la PR #130 de Fati ; aucun commit à son nom |
| Fati | ✅ | Écran détail, base v2, fusion des PR |

## Avancement par filière

### Cyber (Arno, Aloïs, Kiliann)

| Carte | Qui | État | Où |
| --- | --- | --- | --- |
| #77 Envoyer les événements du proxy à l'API | Arno | ✅ Fermée (paquets de 50, secours dans `logs/evenements.jsonl`) | `proxy/cybersentinel.py` |
| #78 Démo de bout en bout ChatGPT → page des alertes | Arno, Fati | ✅ Fermée | `docs/demo.md` |
| #79 Vrai masquage sur ChatGPT | Arno | ✅ Fermée | `proxy/test_masquage.py` |
| #80 Masquage sur Mistral, Claude, Gemini, Copilot | Arno | ✅ Fait (PR #125, dans `main` par #129) | `proxy/cybersentinel.py` |
| #124 Renvoyer les événements restés dans le fichier | Arno | ✅ Fait (PR #127, dans `main` par #129) | `proxy/test_renvoi.py` |
| #114 Script d'installation d'un poste (Livraison) | Cyber | ✅ Fait (PR #128, dans `main` par #129) | `scripts/installer-poste.ps1`, `docs/installation-poste.md` |
| #81, #82 IBAN avec séparateurs, 20 exemples piégeux | Aloïs | ✅ Fermées : 11 règles, 104 exemples OK | `rules/m1.yaml` |
| #83 Erreurs des règles sur les 150 prompts | Aloïs, Imad | ✅ Fermée | `docs/erreurs-m1.md` |
| #84 Relire la PR d'Arno | Aloïs | ✅ Fermée (relecture en commentaire, pas en revue GitHub) | |
| #85 à #88 Exemples M2, `m2_check.py`, mode `--test`, pip vu par le proxy | Kiliann (+ Arno) | ✅ Fermées | `rules/m2.yaml`, `rules/m2_check.py`, `docs/m2-pip-npm.md` |

### Dev (Fati, Yarkin)

| Carte | Qui | État |
| --- | --- | --- |
| #89 Page des alertes branchée sur l'API | Fati | ✅ Fermée |
| #90 Écran « détail d'une alerte » | Fati | ✅ Fermée |
| Base de données v2 (4 tables : postes, règles, événements, historique des statuts) | Fati | ✅ Dans `main` (PR #120, #122), `docs/base-de-donnees.md` |
| #91 Changer le statut depuis le détail (bonus) | Fati | ✅ Fermée (PR #130) : boutons En cours / Traité / Faux positif, commentaire, historique |
| #92, #93, #95 Accès au dépôt, projet en local, écran Statistiques | Yarkin | ✅ Fermées (écran dans la PR #130) |
| #94 Route `GET /stats` + tests | Yarkin | 🟡 Faite (`backend/src/stats.js`, PR #130), carte encore ouverte |

### Data / IA (Elias, Imad, Nolan)

| Carte | Qui | État |
| --- | --- | --- |
| #99 à #101 Reconnaisseurs Presidio FR, remesure, temps de réponse | Imad | ✅ Faits (PR #126, dans `main` par #129, `docs/choix-modele-metriques.md` § 7) |
| #96 à #98 500 prompts, baseline réentraînée, modèle dans `detect()` | Nolan | ⚠ Cartes fermées, mais `data/prompts_v2.csv` n'existe sur aucune branche |
| #106 Tests `pytest` de `detect()` | Elias | ✅ 47 tests (`tests/test_detect.py`), dans `main` (PR #132) |
| #107 Tests à chaque PR avec GitHub Actions | Elias | ✅ `.github/workflows/tests.yml`, dans `main` (PR #132) |
| #108 Script de rejeu des prompts de démo | Elias | ✅ `scripts/rejouer_demo.py` + `data/demo_prompts.csv`, testé avec l'API et une vraie base : 34 alertes en une commande |
| #103 Double annotation de 100 prompts | Elias | ✅ Accord 100 % sur sensible / non sensible, 97 % sur l'étiquette (κ = 0,96). Décisions à valider par Nolan (`docs/guide-annotation.md` § 7) |
| #104 Retours du jury | Elias | ✅ `docs/retours-jury-oral-intermediaire.md`, responsables à valider |
| #105 Ce compte rendu | Elias | ✅ |

## Mesures de la détection

Sur `data/prompts_v1.csv` (150 prompts), d'après `docs/erreurs-m1.md` et `docs/choix-modele-metriques.md` § 7 :

| Métrique | Séance 2 : règles seules | Séance 3 : règles M1 v2 seules | Séance 3 : règles v2 + Presidio | Objectif |
| --- | --- | --- | --- | --- |
| Rappel | 60 % | 74 % | **98 %** | ≥ 90 % ✅ |
| Rappel critique | 72 % | **97 %** | **97 %** | ≥ 95 % ✅ |
| Fausses alertes | 8 % | **0 %** | 7 % | ≤ 10 % ✅ |
| Temps par prompt (95ᵉ centile) | 0,1 ms | 0,3 ms | 9 à 47 ms selon la charge | ≤ 50 ms 🟡 |

- La santé reste la faiblesse des règles (1/18) : c'est Presidio, via les noms, qui rattrape 16 prompts santé sur 18. Un vrai classifieur reste nécessaire pour la santé sans nom, et pour ne plus alerter sur un nom seul (« Paul », « Victor Hugo »).
- **Le temps de réponse est le point à surveiller** : Presidio dépasse 50 ms sur les longs prompts (2 000 caractères).
- 150 prompts, c'est peu (un prompt ≈ 1,2 point de rappel) : il faut le jeu de 500 prompts de Nolan pour confirmer.

## Kanban en fin de séance (16 h)

- **Séance 3 : 33 cartes fermées sur 34** (#75 à #108). Seule #94 (`GET /stats`, Yarkin) reste ouverte, alors que la route est faite (PR #130).
- #80, #99, #100, #101, #124 et #114 ont été fermées après la fusion de `cyber` dans `main` (#129).
- Livraison : #114 fermée (script d'installation) ; #113 fermée, mais le tableau de bord n'est pas encore dans `docker-compose.yml` de `main` (à vérifier) ; #115 (release v1.0) ouverte.
- Séance 2 : #24 (« un commit chacun ») reste ouverte, Yarkin n'a toujours pas de commit. #36 et #37 sont fermées (reprises par #85 et #86). #51 est fermée.

## Points à vérifier

- **Relecture des PR (#76)** : les 19 PR fusionnées aujourd'hui (#109 à #132) n'ont **aucune revue GitHub** ; la PR #129 (`cyber` → `main`) a été fusionnée 3 minutes après son ouverture, et 4 PR de Fati vers `main` ont été fusionnées par elle-même. La relecture d'Aloïs sur #117 est notée dans le titre, pas dans l'outil. À partir de la séance 4 : bouton *Reviewers*, et la CI (#107) doit être verte avant de fusionner. Pour l'imposer vraiment, Fati (propriétaire du dépôt) peut activer une règle de protection sur `main` : *Settings → Branches → Require a pull request review* et *Require status checks* (« Tests »).
- **Nolan (#96 à #98)** : `data/prompts_v2.csv`, la baseline réentraînée et l'option du modèle dans `detect()` ne sont sur aucune branche du dépôt. À pousser, ou rouvrir les cartes.
- **Revue après coup de la PR #129 (proxy + Presidio)** : les chiffres annoncés sont exacts, mais `proxy/cybersentinel.py` ne traite pas bien les détections de Presidio. À corriger par Arno avant la démo :
  1. **RGPD** : un nom trouvé par Presidio reste **en clair** dans l'extrait des autres données (ex. `Rappelle Mme Sandrine Morel au 06 ** ** ** 78…` stocké en base) ;
  2. l'événement d'un nom part avec `regle = "modele"`, `detecteur = "regle"` et un extrait vide ;
  3. `prechauffer()` n'est pas appelé au démarrage : le premier prompt bloque le proxy environ 3 s ;
  4. une donnée « bloquer » trouvée seulement par Presidio part en clair.
  Moins urgents : la clé privée de la CA reste sur le poste après `-Desinstaller`, et `logs/evenements.jsonl` n'est jamais purgé (30 jours prévus dans `docs/rgpd.md`).
- **Branche `cyber` de nouveau en avance** : « tous les navigateurs » (#131) et le correctif de l'installeur (#134, ouverte) ne sont que dans `cyber`. Mettre `cyber` à jour avec `main` avant la prochaine PR vers `main`.
- **Yarkin** : la carte #94 est à fermer (route faite dans #130). Lui faire pousser ses prochains commits à son nom : il n'a toujours aucun commit (#24, séance 2).

## Changements pour le planning et le dossier Ydays

- Le jalon de la séance 3 est atteint, et une partie de celui des séances 4-5 aussi (masquage réel, 5 IA). **La démo M1 complète est en avance**.
- Nouveau chantier « Livraison » (#113 à #115) : tableau de bord dans `docker-compose`, script d'installation d'un poste (fait, #128), release v1.0.
- Retours du jury (oral intermédiaire) : 7 sujets business répartis des séances 4 à 10, sans prendre de temps à la démo (`docs/retours-jury-oral-intermediaire.md`).

| | Séance 4 | Séance 5 | Séances 6 et 7 | Séances 8 à 11 |
| --- | --- | --- | --- | --- |
| Jalon | CI verte et une revue sur toutes les PR, correctifs Presidio du proxy | Démo M1 complète (5 IA, bloquer / masquer, réglages) | M1 + M2 finis, bonus ? | Soutenance |
| **Cyber** | Correctifs Presidio du proxy, `cyber` à jour avec `main`, M2 branché dans le proxy | Réglages lus par le proxy, M2 vérifié sur pip et npm | M2 bloque, lab VM de démo, installation d'un poste | Bonus M3, démo finale |
| **Dev** | Route et page des réglages (maquette 03), tableau de bord dans Docker | Réglages lus par le proxy, tests de bout en bout | Alertes M2 dans le tableau de bord | Finitions, deck (Fati) |
| **Data/IA** | Prompts v2 (500) dans le dépôt, décisions d'annotation appliquées, remesure | Modèle v1 pour la santé, seuil réglable | Presidio plus rapide (arrière-plan ou limité), score expliqué | Bonus M4, résultats chiffrés pour le dossier |
| **Business** | Marché et concurrence | Différenciation, financement | Prix, prestations, vente B2B | Deck allégé |

La répartition de la séance 4, personne par personne : `docs/repartition-seance-04.md`.

## À décider au point de fin

- [ ] Qui relit désormais les PR de chaque filière (binômes de relecture) ?
- [ ] Activer la protection de `main` (revue + tests obligatoires) ?
- [ ] Valider les responsables des retours du jury.
- [ ] Nolan valide les 8 décisions de la double annotation.
- [ ] Toujours ouvert depuis la séance 2 : on teste les IA en mode connecté, ou seulement sans compte pour la démo ?
