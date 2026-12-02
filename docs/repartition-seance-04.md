# Répartition, séance 4

Préparée par Elias à la fin de la séance 3 (2 décembre 2026), d'après le compte rendu (`docs/comptes-rendus/seance-03.md`), la revue de la PR #129 et les retours du jury (`docs/retours-jury-oral-intermediaire.md`). **À valider en équipe dans la première heure de la séance 4**, puis une carte GitHub par tâche (Kanban).

★ = prioritaire. Si la personne est absente, son binôme de secours reprend ses tâches ★.

## Objectif de la séance

**Un pipeline propre avant d'aller plus loin :** chaque PR est relue et a ses tests au vert, le proxy ne stocke plus aucun nom en clair, et tout le travail en cours (`cyber`, prompts v2) est dans `main`. En parallèle, on lance la page des réglages et le branchement de M2 dans le proxy.

Ce qu'on veut en fin de séance :

1. Les correctifs Presidio du proxy sont dans `main` (plus aucun nom en clair dans les extraits).
2. `cyber` est fusionnée dans `main`, après relecture.
3. Le jeu de 500 prompts est dans le dépôt, et les mesures sont refaites dessus.
4. L'API a une route des réglages, et la page des réglages a commencé.
5. Un `pip install` vu par le proxy produit un événement M2 dans la base.
6. Toutes les PR de la journée ont une revue GitHub et des tests verts.

## Règles de la journée (tous)

| | Règle | Terminée quand… |
| --- | --- | --- |
| ★ | Mettre sa branche à jour avec `main` avant de coder (`git pull origin main`) | Le projet démarre chez chacun, tests verts |
| ★ | **Une PR = une revue GitHub par une autre filière**, avec les tests (onglet *Checks*) au vert. Personne ne fusionne sa propre PR | Toutes les PR fusionnées dans la journée ont une revue « Approve » |
| ★ | Chacun pousse son travail **depuis son propre compte GitHub**, pour que tout le monde soit visible dans l'historique | Chacun a au moins un commit dans la journée |

Binômes de relecture proposés (une autre filière relit) :

| Auteur de la PR | Relu par |
| --- | --- |
| Arno, Aloïs, Kiliann (Cyber) | Imad ou Nolan (Data) |
| Fati, Yarkin (Dev) | Aloïs ou Kiliann (Cyber) |
| Elias, Imad, Nolan (Data) | Fati ou Yarkin (Dev) |

## Cyber

### Arno

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | **Corriger le traitement de Presidio dans le proxy** (revue de la PR #129) : masquer aussi les zones Presidio dans les extraits, événement `regle = "presidio.…"` et `detecteur = "modele"`, `prechauffer()` dans `running()`, masquer avant l'envoi une donnée « bloquer » trouvée par Presidio seul | Un test de `proxy/test_masquage.py` prouve qu'aucun extrait ne contient « Sandrine Morel » pour « Rappelle Mme Sandrine Morel au 06 12 34 56 78 » |
| ★ | Mettre `cyber` à jour avec `main`, puis PR `cyber` → `main` avec « tous les navigateurs » (#131) et le correctif de l'installeur (#134) | PR fusionnée après une revue, CI verte |
| | Purger `logs/evenements.jsonl` et `logs/envoyes.txt` (événements envoyés ou de plus de 30 jours) | Test dans `proxy/test_renvoi.py` |

Les corrections des 4 premiers points existent déjà, testées : PR #133 fermée, branche `fix/proxy-presidio`. Arno peut les reprendre ou les refaire.

### Aloïs

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | Relire la PR d'Arno sur Presidio, en vérifiant le point RGPD | Revue « Approve » ou demandes de changement sur la PR |
| ★ | Règles restantes (`docs/erreurs-m1.md`) : salaire nominatif (3 ratés en `finance`), le mot de passe sans mot-clé | `--test` toujours vert, `rules/evaluer_m1.py` remesuré |
| | Note RGPD : ajouter la clé privée de la CA à supprimer en fin de projet, et la purge des journaux du proxy | `docs/rgpd.md` à jour |
| | Valider la table catégorie → priorité du modèle (point ouvert de `docs/detect.md`) | Case cochée dans `docs/detect.md` |

### Kiliann

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | Brancher `rules/m2_check.py` dans le proxy : un `pip install` ou `npm install` vu par le proxy (#88) est vérifié, puis un événement M2 part à l'API (`source.module = "M2"`, `type_donnee = "PAQUET_SUSPECT"`) | Un `pip install` d'un paquet suspect de `rules/m2.yaml` apparaît dans la page des alertes |
| | Tests de ce branchement, comme `proxy/test_masquage.py` | 0 échec, lancé par la CI |

Binôme : Arno.

## Dev

### Fati

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | Page « réglages » (maquette `docs/maquettes/03-reglages.pdf`) : l'action par type de donnée (bloquer, masquer, alerter), branchée sur la route de Yarkin | La page affiche et enregistre les réglages |
| ★ | Ne plus fusionner ses propres PR : demander une revue (binômes ci-dessus) | Aucune auto-fusion dans la journée |
| | Vérifier la carte Livraison #113 : elle est fermée, mais le tableau de bord n'est pas dans `docker-compose.yml` de `main` | Le front démarre avec `docker compose up`, ou la carte est rouverte |

### Yarkin

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | Routes `GET /reglages` et `PUT /reglages` dans l'API (action par type de donnée, stockée en base) + tests dans `backend/test/` + `docs/api.md` | `npm test` vert avec les nouveaux tests |
| ★ | Pousser ses commits depuis son propre compte GitHub, pour que son travail soit visible (ferme #24 de la séance 2) | Au moins un commit de Yarkin dans `main` |

Binôme : Fati. Le proxy lira ces réglages en séance 5 (Cyber).

## Data / IA

### Elias

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | Animer la séance (début, midi, fin) et créer les cartes de la séance 4 à partir de ce document | Une carte par tâche, chacune avec son responsable |
| ★ | Proposer à Fati (propriétaire du dépôt) la protection de `main` : revue obligatoire et tests « Tests » obligatoires | Règle activée, ou décision notée dans le compte rendu |
| ★ | Retours du jury, point 1 : **marché et concurrence**, avec Imad | Tableau des concurrents (prix, cible, ce qu'ils font ou non) dans `docs/` |
| | Compte rendu de la séance 4 et planning du dossier Ydays à jour | `docs/comptes-rendus/seance-04.md` |

### Nolan

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | Pousser ce qui manque de la séance 3 : `data/prompts_v2.csv` (500 prompts), la baseline réentraînée et l'option du modèle dans `detect()` (#96 à #98, fermées mais absentes du dépôt) | Les fichiers sont dans `main`, `pytest` reste vert |
| ★ | Valider les 8 décisions de la double annotation (`docs/guide-annotation.md` § 7) et les appliquer à `data/prompts_v1.csv` | Colonnes `etiquette` et `piege` à jour, relues par Elias |

Binôme : Elias.

### Imad

| | Tâche | Terminée quand… |
| --- | --- | --- |
| ★ | Remesurer règles + Presidio sur les 500 prompts de Nolan (rappel, rappel critique, fausses alertes, temps) | Tableau mis à jour dans `docs/choix-modele-metriques.md` |
| ★ | Tenir le temps de réponse sous 50 ms (95ᵉ centile) : Presidio limité aux prompts courts, ou en arrière-plan | Temps mesuré sur les prompts longs, choix noté dans `docs/detect.md` |
| | Retours du jury, point 1 : **marché et concurrence** (pilote), avec Elias | Voir la tâche d'Elias |

Binôme : Aloïs.

## Synchro

1. **Début (première heure)** : valider ce document, créer les cartes, mettre chaque branche à jour avec `main`.
2. **Midi (10 min)** : chacun montre où il en est. Point d'attention : les correctifs Presidio d'Arno.
3. **Fin (20 min)** : chacun montre son livrable. Les PR sont relues et fusionnées **avant** de partir.

## Après la séance 4 (pour mémoire)

- Séance 5 : **démo M1 complète** (5 IA, bloquer ou masquer, réglages lus par le proxy). Business : différenciation et financement.
- Séances 6 et 7 : M2 qui bloque pip et npm, modèle pour la santé, VM de démo.
