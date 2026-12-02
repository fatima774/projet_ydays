# Base de données CyberSentinel

Version 2 du 02/12/2026 (séance 3). Script : `backend/db/init.sql`. Accès depuis le code : `backend/src/db.js` uniquement.

## Pourquoi 4 tables

La version 1 rangeait tout dans une seule table `evenements`. Le nom du poste et le code de la règle y étaient recopiés à chaque ligne, et on ne gardait pas de trace des changements de statut.

La version 2 garde `evenements` au centre et en sort ce qui se répète ou ce qui doit être suivi :

| Table | Une ligne = | Rempli par |
|---|---|---|
| `postes` | un PC surveillé | l'API, automatiquement au premier événement du PC |
| `regles` | une règle de détection (`m1.iban`, `m2.typosquatting`, `modele`) | `init.sql` pour les règles M1 connues, puis l'API automatiquement à la première détection d'une nouvelle règle |
| `evenements` | une décision du proxy sur une donnée détectée | l'API, à chaque `POST /events` |
| `historique_statuts` | un changement de statut fait par un analyste | l'API, à chaque `PATCH /alerts/:id` |

On s'arrête là : les alertes arrivent en masse, l'écriture doit rester simple et rapide.

## MCD (modèle conceptuel)

```mermaid
erDiagram
    POSTE ||--o{ EVENEMENT : "envoie"
    REGLE ||--o{ EVENEMENT : "déclenche"
    EVENEMENT ||--o{ HISTORIQUE_STATUT : "a pour suivi"

    POSTE {
        string nom
        datetime premier_evenement
        datetime dernier_evenement
    }
    REGLE {
        string code
        string libelle
        datetime premiere_detection
    }
    EVENEMENT {
        uuid id
        datetime date_detection
        string module
        string site_ia
        string type_donnee
        string detecteur
        decimal score
        string etiquette
        string explication
        string action
        string extrait_masque
        string statut
        string commentaire
    }
    HISTORIQUE_STATUT {
        string ancien_statut
        string nouveau_statut
        string commentaire
        datetime modifie_le
    }
```

Cardinalités :

- un poste envoie **0 à n** événements ; un événement vient d'**un seul** poste ;
- une règle déclenche **0 à n** événements ; un événement est déclenché par **une seule** règle ;
- un événement a **0 à n** lignes d'historique ; une ligne d'historique concerne **un seul** événement.

## MLD (modèle logique)

- **postes** (<u>id</u>, nom *unique*, premier_evenement, dernier_evenement)
- **regles** (<u>id</u>, code *unique*, libelle, premiere_detection)
- **evenements** (<u>id</u>, requete_id, date_detection, #poste_id, #regle_id, module, site_ia, type_donnee, detecteur, score, etiquette, explication, action, extrait_masque, version_modele, latence_ms, statut, commentaire, recu_le)
- **historique_statuts** (<u>id</u>, #evenement_id, ancien_statut, nouveau_statut, commentaire, modifie_le)

<u>souligné</u> = clé primaire, # = clé étrangère. Supprimer un événement supprime son historique (`ON DELETE CASCADE`).

## Choix à connaître

1. **`type_donnee` et `explication` restent dans `evenements`, pas dans `regles`.** Quand le modèle détecte seul, le proxy envoie `regle: "modele"` : une même « règle » trouve alors des IBAN, des e-mails, des noms… Et l'explication change d'une alerte à l'autre (elle cite le site, le contexte).
2. **Un poste ou une règle inconnus ne font jamais refuser une alerte.** L'API les crée à la volée (`INSERT … ON DUPLICATE KEY UPDATE`). Ajouter une règle dans `rules/m1.yaml` ne demande donc rien côté base. Seul son libellé reste vide tant qu'on ne l'ajoute pas à `init.sql`.
3. **`statut` et `commentaire` restent aussi dans `evenements`** : c'est l'état actuel, lu par la liste sans jointure. `historique_statuts` garde tout le reste.
4. **Pas de table `utilisateurs` pour l'instant.** Elle ne sert que s'il y a une connexion au tableau de bord (mots de passe chiffrés, sessions). Le jour où on la fait : table `utilisateurs` + colonne `utilisateur_id` dans `historique_statuts`.
5. **Toutes les dates sont en UTC.**
6. **La donnée sensible n'est jamais stockée** : seulement `extrait_masque` (200 caractères au plus, déjà masqué par le proxy).

## Ce que l'API renvoie de plus

Le format des alertes ne change pas (`docs/format-evenement.md`). Deux champs s'ajoutent :

- `regle_libelle` : nom lisible de la règle (`"IBAN"`), ou `null` ;
- `historique` (seulement dans `GET /alerts/:id` et `PATCH /alerts/:id`) : les changements de statut, du plus ancien au plus récent.

## Passer de la version 1 à la version 2

Les données de la version 1 sont des données de test : on repart d'une base vide.

**XAMPP (phpMyAdmin)** : base `cybersentinel` → cocher la table `evenements` → **Supprimer**. Puis onglet **Importer** → `backend/db/init.sql`.

**Docker** : `docker compose down -v` puis `docker compose up --build` (le `-v` efface l'ancienne base).

**Vider et recréer la base v2** (phpMyAdmin → base `cybersentinel` → onglet **SQL**). Les tables sont reliées : il faut les supprimer dans cet ordre, sinon MySQL refuse (`#1451`).

```sql
DROP TABLE IF EXISTS historique_statuts;
DROP TABLE IF EXISTS evenements;
DROP TABLE IF EXISTS postes;
DROP TABLE IF EXISTS regles;
```

Puis onglet **Importer** → `backend/db/init.sql`.

Pour remettre des alertes d'exemple : `cd backend` puis `npm run exemples` (API lancée).

## Tester

```bash
cd backend
npm test                                  # routes, avec une fausse base (sans MySQL)
DB_TEST=1 DB_HOST=127.0.0.1 npm test      # en plus : db.js sur la vraie base
```

Sous PowerShell : `$env:DB_TEST="1"; $env:DB_HOST="127.0.0.1"; npm test`.
Les tests sur la vraie base ajoutent des lignes : à lancer sur une base de test, pas sur la base de démo.

## Base partagée (prochaine étape)

Le principe d'un SIEM : **une seule base**, sur la machine du SIEM. Tous les proxys envoient à la même API, le tableau de bord lit la même API. La base sur chaque PC ne sert qu'à développer.

Pour une démo à plusieurs PC :

1. un PC fait serveur : XAMPP + API + tableau de bord ;
2. sur les autres PC, le proxy envoie à ce PC : `mitmweb --set http2=false -s proxy/cybersentinel.py --set cs_api=http://<IP du PC serveur>:3000` ;
3. le pare-feu Windows du PC serveur doit laisser passer le port 3000.

Le wifi de l'école isole souvent les appareils entre eux. Si les PC ne se voient pas, passer par le partage de connexion d'un téléphone.
