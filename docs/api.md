# API CyberSentinel

L'API fait le lien entre le proxy, la base et le tableau de bord. Elle tourne sur http://localhost:3000.

```
Proxy (addon)  --POST /events-->  API Node.js  -->  MySQL
Tableau de bord  <--GET /alerts--  API Node.js  <--  MySQL
```

## Stack

| Partie | Technologie |
| --- | --- |
| API | Node.js 22 + Express 5 |
| Base de données | MySQL 8.4 |
| Lancement | Docker Compose (`docker compose up`) |
| Tableau de bord | React + Vite (`frontend/`) |

Le proxy et la détection (`detect()`, règles, modèle) restent en Python : ils parlent à l'API en HTTP et en JSON, le langage de l'API ne change rien pour eux.

## Décisions prises sur le format d'événement

Ce sont les 4 points de [`format-evenement.md`](format-evenement.md) à trancher côté API :

| Question | Décision |
| --- | --- |
| Noms des champs : français ou anglais ? | **Français**, exactement comme dans `format-evenement.md` |
| Ajouter `requete_id` ? | **Oui**, facultatif. Un UUID commun aux événements d'une même requête (un événement par donnée détectée) |
| `source.module` : champ à part ou déduit de `regle` ? | **Champ à part**, obligatoire (`M1`, `M2` ou `M3`) |
| Table : une colonne par champ ou JSON ? | **Une colonne par champ** (table `evenements`) : plus simple pour filtrer et compter. Depuis la version 2, le poste et la règle sont dans leurs propres tables (`postes`, `regles`) : voir [`base-de-donnees.md`](base-de-donnees.md) |

L'API ajoute 3 champs pour le suivi : `statut` (`nouveau` par défaut), `commentaire` et `recu_le`, ainsi que `regle_libelle` (nom lisible de la règle, ou `null`).

Un poste ou une règle encore inconnus ne font **jamais** refuser un événement : l'API les crée dans la base.

## Routes

### `GET /health`

Vérifie que l'API et la base répondent.

```json
{ "statut": "ok", "base": "ok" }
```

### `POST /events` (le proxy)

Reçoit **un** événement ou une **liste** d'événements (50 maximum), au format de `format-evenement.md`.

| Réponse | Quand |
| --- | --- |
| `201` `{ "enregistres": 2, "ids": [...] }` | Tout est enregistré |
| `400` `{ "erreur": "...", "details": ["score : nombre entre 0 et 1", ...] }` | Un champ manque ou est incorrect : rien n'est enregistré |
| `409` | Un événement avec le même `id` existe déjà |

Rappels du format : `date` en UTC (`2026-11-12T10:42:07Z`), `score` entre 0 et 1, `etiquette` obligatoire pour M1, `extrait_masque` de 200 caractères maximum, **jamais la donnée en clair**.

### `GET /alerts` (le tableau de bord)

Liste les alertes, les plus récentes d'abord. Les événements dont l'action est `laisser` ne sont pas des alertes et n'apparaissent pas.

Filtres facultatifs, à combiner : `action`, `type_donnee`, `site_ia`, `module`, `statut`, `depuis` (date ISO). Pagination : `limite` (50 par défaut, 200 au maximum) et `decalage`.

Exemple : `GET /alerts?action=bloquer&statut=nouveau&limite=20`

```json
{
  "total": 1,
  "limite": 20,
  "decalage": 0,
  "alertes": [
    {
      "id": "6f1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a11",
      "requete_id": "…",
      "date": "2026-11-12T10:42:07.000Z",
      "source": { "poste": "pc-test-01", "module": "M1" },
      "site_ia": "chatgpt.com",
      "type_donnee": "IBAN",
      "regle": "m1.iban",
      "regle_libelle": "IBAN",
      "detecteur": "regle",
      "score": 1,
      "etiquette": "finance",
      "explication": "IBAN français valide (clé de contrôle correcte) détecté dans le prompt.",
      "action": "bloquer",
      "extrait_masque": "…virer 1 200 € sur FR76 **** **** **** **** **** 189 avant…",
      "version_modele": null,
      "latence_ms": 4,
      "statut": "nouveau",
      "commentaire": null,
      "recu_le": "2026-11-12T10:42:07.120Z"
    }
  ]
}
```

### `GET /alerts/:id`

Le détail d'une alerte : même format qu'une ligne de la liste, plus `historique`, la liste de ses changements de statut (du plus ancien au plus récent). `404` si elle n'existe pas.

```json
"historique": [
  { "ancien_statut": "nouveau", "nouveau_statut": "en_cours", "commentaire": null, "modifie_le": "2026-12-02T12:48:18.548Z" },
  { "ancien_statut": "en_cours", "nouveau_statut": "traite", "commentaire": "Utilisateur prévenu", "modifie_le": "2026-12-02T12:48:18.559Z" }
]
```

### `PATCH /alerts/:id`

L'analyste change le statut et/ou ajoute un commentaire.

```json
{ "statut": "traite", "commentaire": "Utilisateur prévenu" }
```

Statuts possibles : `nouveau`, `en_cours`, `traite`, `faux_positif`.

Chaque modification est notée dans la table `historique_statuts` (sauf si on renvoie le même statut sans commentaire). La réponse est l'alerte à jour, avec son `historique`.

### `GET /stats` (page Statistiques)

Les chiffres de la page Statistiques (maquette `docs/maquettes/04-statistiques.pdf`) sur les `jours` derniers jours, aujourd'hui compris. Les jours sont comptés en UTC.

| Paramètre | Valeur |
| --- | --- |
| `jours` | Entier de 1 à 90, 7 par défaut. Sinon `400`. |

Comme pour `GET /alerts`, seules les alertes comptent : les événements `laisser` sont ignorés.

```json
{
  "periode": { "jours": 7, "depuis": "2026-11-26T00:00:00.000Z", "jusqua": "2026-12-02T09:56:02.504Z" },
  "totaux": {
    "alertes": 3,
    "requetes": 2,
    "bloquees": 1,
    "masquees": 1,
    "alertees": 1,
    "faux_positifs": 1,
    "latence_moyenne_ms": 6
  },
  "par_jour": [
    { "jour": "2026-11-26", "bloquer": 0, "masquer": 0, "alerter": 0 },
    "… un objet par jour, y compris les jours sans alerte …",
    { "jour": "2026-12-02", "bloquer": 1, "masquer": 1, "alerter": 0 }
  ],
  "par_type_donnee": [{ "type_donnee": "IBAN", "total": 2 }, { "type_donnee": "E-mail", "total": 1 }],
  "par_site_ia": [{ "site_ia": "chatgpt.com", "total": 2 }, { "site_ia": "gemini.google.com", "total": 1 }],
  "par_detecteur": { "regle": 2, "modele": 1, "les_deux": 0 }
}
```

| Champ | Sens |
| --- | --- |
| `totaux.alertes` | Nombre d'événements (un par donnée détectée) |
| `totaux.requetes` | Nombre de requêtes avec au moins une alerte (événements regroupés par `requete_id`) |
| `totaux.bloquees`, `masquees`, `alertees` | Événements par action |
| `totaux.faux_positifs` | Alertes passées au statut `faux_positif` par un analyste |
| `totaux.latence_moyenne_ms` | Temps moyen de détection, `null` s'il n'y a aucune alerte |

**Limite :** la maquette affiche aussi le nombre de **requêtes analysées** (avec ou sans donnée sensible). L'API ne le connaît pas : aujourd'hui le proxy n'envoie un événement que lorsqu'il trouve quelque chose. Pour l'ajouter, il faudra que le proxy compte aussi les requêtes sans détection (à voir avec la cyber).

## Ce qui reste à faire

- **Authentification** (connexion, rôles analyste et administrateur) : pas encore en place. L'API ne doit tourner que sur le réseau de test.
- **Réglages** (action par type de donnée) lus par le proxy.
- **Requêtes analysées** : un compteur des requêtes sans détection, pour la page Statistiques.