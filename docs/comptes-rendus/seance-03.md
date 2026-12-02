# Compte rendu, séance 3 (2 décembre 2026)

Rédigé par Elias (carte S3 · 31, #105), d'après l'état des branches `main`, `cyber`, `dev` et du Kanban GitHub **vers 15 h**. Les lignes marquées « à confirmer » sont à compléter au point de fin.

## Objectif de la journée

Un faux IBAN tapé dans ChatGPT apparaît dans la base, même si l'écran est encore brut (fixé à la fin de la séance 2).

## En bref

**L'objectif est atteint, et dépassé.** La chaîne marche de bout en bout : un prompt tapé dans ChatGPT passe par le proxy, `detect()` trouve la donnée, l'événement part à l'API, s'enregistre dans MySQL et s'affiche dans la page des alertes et dans le nouvel écran de détail (#78). En plus de l'objectif, le proxy **masque vraiment** la donnée avant l'envoi à ChatGPT (#79), et le masquage marche aussi sur Mistral, Claude, Gemini et Copilot (PR #125, branche `cyber`). M2 a ses exemples et son script de vérification. Côté détection, règles M1 v2 + Presidio atteignent les objectifs de rappel et de fausses alertes.

Deux points de méthode restent à corriger : **aucune PR n'a été relue** (13 PR fusionnées sans revue) et la branche `cyber` n'est pas encore fusionnée dans `main`.

## Présents / absents

| Membre | Présent | Remarque |
| --- | --- | --- |
| Elias | à confirmer | |
| Imad | ✅ | Couche Presidio dans `detect()` (PR #126) |
| Nolan | ✅ | Cartes #96 à #98 fermées, mais fichiers introuvables (voir « Points à vérifier ») |
| Arno | ✅ | Envoi à l'API, masquage, renvoi des événements |
| Aloïs | ✅ | Règles M1 v2, analyse des erreurs |
| Kiliann | ✅ | Exemples et script M2 |
| Yarkin | à confirmer | Cartes #92 à #95 assignées, aucune activité visible sur GitHub |
| Fati | ✅ | Écran détail, base v2, fusion des PR |

## Avancement par filière

### Cyber (Arno, Aloïs, Kiliann)

| Carte | Qui | État | Où |
| --- | --- | --- | --- |
| #77 Envoyer les événements du proxy à l'API | Arno | ✅ Fermée (paquets de 50, secours dans `logs/evenements.jsonl`) | `proxy/cybersentinel.py` |
| #78 Démo de bout en bout ChatGPT → page des alertes | Arno, Fati | ✅ Fermée | `docs/demo.md` |
| #79 Vrai masquage sur ChatGPT | Arno | ✅ Fermée | `proxy/test_masquage.py` |
| #80 Masquage sur Mistral, Claude, Gemini, Copilot | Arno | 🟡 Fait (PR #125 dans `cyber`), carte à fermer après fusion dans `main` | `proxy/cybersentinel.py` |
| #124 Renvoyer les événements restés dans le fichier | Arno | 🟡 Fait (PR #127 dans `cyber`), carte à fermer après fusion dans `main` | `proxy/test_renvoi.py` |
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
| #91 Changer le statut depuis le détail (bonus) | Fati | Ouverte (la route `PATCH /alerts/:id` existe déjà côté API) |
| #92 à #95 Accès au dépôt, projet en local, `GET /stats`, écran statistiques | Yarkin | Ouvertes, à confirmer |

### Data / IA (Elias, Imad, Nolan)

| Carte | Qui | État |
| --- | --- | --- |
| #99 à #101 Reconnaisseurs Presidio FR, remesure, temps de réponse | Imad | 🟡 Faits (PR #126 dans `cyber`, `docs/choix-modele-metriques.md` § 7), cartes à fermer après fusion dans `main` |
| #96 à #98 500 prompts, baseline réentraînée, modèle dans `detect()` | Nolan | ⚠ Cartes fermées, mais `data/prompts_v2.csv` n'existe sur aucune branche |
| #106 Tests `pytest` de `detect()` | Elias | ✅ 47 tests (`tests/test_detect.py`), branche `data` |
| #107 Tests à chaque PR avec GitHub Actions | Elias | ✅ `.github/workflows/tests.yml`, branche `data` |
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

## Kanban en fin de séance (vers 15 h)

- **Séance 3 : 16 cartes fermées sur 34** (#75 à #108), plus #124 et les 3 cartes « Livraison » (#113 à #115) ouvertes pour plus tard.
- Cartes faites mais qui attendent la fusion de `cyber` dans `main` : #80, #99, #100, #101, #124.
- Cartes d'Elias : faites, PR `data` → `main` ouverte ; elles seront fermées à la fusion.
- Séance 2 : #24 (« un commit chacun ») reste ouverte, Yarkin n'a toujours pas de commit. #36 et #37 sont fermées (reprises par #85 et #86). #51 est fermée.

## Points à vérifier

- **Relecture des PR (#76)** : les 13 PR fusionnées aujourd'hui (#109 à #127) n'ont **aucune revue GitHub**, et 3 PR de Fati vers `main` ont été fusionnées par elle-même. La relecture d'Aloïs sur #117 est notée dans le titre, pas dans l'outil. À partir de la séance 4 : bouton *Reviewers*, et la CI (#107) doit être verte avant de fusionner. Pour l'imposer vraiment, Fati (propriétaire du dépôt) peut activer une règle de protection sur `main` : *Settings → Branches → Require a pull request review* et *Require status checks* (« Tests »).
- **Branche `cyber` pas fusionnée dans `main`** : le masquage des 5 IA, la couche Presidio et le renvoi des événements ne sont que dans `cyber`. La fusion `main` + `cyber` passe sans conflit (vérifié). PR `cyber` → `main` ouverte, à relire par quelqu'un de Dev ou de Data.
- **Nolan (#96 à #98)** : `data/prompts_v2.csv`, la baseline réentraînée et l'option du modèle dans `detect()` ne sont sur aucune branche du dépôt. À pousser, ou rouvrir les cartes.
- **Événements Presidio dans le proxy** : `proxy/cybersentinel.py` traite toute détection qui ne vient pas des règles comme une détection du modèle. Un nom trouvé par Presidio part donc avec `regle = "modele"` et un extrait vide, alors que Presidio donne la position exacte. `scripts/rejouer_demo.py` fait déjà la différence (`presidio.personne`, extrait masqué). À corriger par Arno dans `evenement()`.
- **Yarkin** : aucune activité visible ; ses 4 cartes (#92 à #95) et la route `GET /stats` attendent.

## Changements pour le planning et le dossier Ydays

- Le jalon de la séance 3 est atteint, et une partie de celui des séances 4-5 aussi (masquage réel, 5 IA). **La démo M1 complète est en avance**, sous réserve de fusionner `cyber`.
- Nouveau chantier « Livraison » (#113 à #115) : tableau de bord dans `docker-compose`, script d'installation d'un poste, release v1.0. Une branche `feat/installer-poste` existe déjà.
- Retours du jury (oral intermédiaire) : 7 sujets business répartis des séances 4 à 10, sans prendre de temps à la démo (`docs/retours-jury-oral-intermediaire.md`).

| | Séance 4 | Séance 5 | Séances 6 et 7 | Séances 8 à 11 |
| --- | --- | --- | --- | --- |
| Jalon | `cyber` dans `main`, CI verte, écran statistiques | Démo M1 complète (5 IA, bloquer / masquer, réglages) | M1 + M2 finis, bonus ? | Soutenance |
| **Cyber** | Réglages lus par le proxy, correction des événements Presidio | M2 dans le proxy (pip, npm) | M2 bloque, lab VM de démo, installation d'un poste | Bonus M3, démo finale |
| **Dev** | `GET /stats` + écran statistiques, changement de statut | Page réglages | Alertes M2, tableau de bord dans Docker | Finitions, deck (Fati) |
| **Data/IA** | Prompts v2 (500) dans le dépôt, décisions d'annotation appliquées, remesure | Modèle v1 pour la santé, seuil réglable | Presidio plus rapide (arrière-plan ou limité), score expliqué | Bonus M4, résultats chiffrés pour le dossier |
| **Business** | Marché et concurrence | Différenciation, financement | Prix, prestations, vente B2B | Deck allégé |

## À décider au point de fin

- [ ] Qui relit la PR `cyber` → `main` (quelqu'un hors Cyber) ?
- [ ] Activer la protection de `main` (revue + tests obligatoires) ?
- [ ] Valider les responsables des retours du jury.
- [ ] Nolan valide les 8 décisions de la double annotation.
- [ ] Toujours ouvert depuis la séance 2 : on teste les IA en mode connecté, ou seulement sans compte pour la démo ?
