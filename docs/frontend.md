# Tableau de bord (frontend) : règles communes

À lire avant de toucher à `frontend/`. Ces règles servent à ce que nos pages (Fati, Yarkin) restent compatibles entre elles et avec l'API.

## Lancer

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

L'API doit tourner sur `http://localhost:3000` (voir `docs/api.md`). Pour une autre adresse : fichier `frontend/.env` avec `VITE_API_URL=http://...`.

## Pages

| Adresse | Fichier | Contenu |
|---|---|---|
| `/` | (redirection) | renvoie vers `/alertes` |
| `/alertes` | `src/pages/ListeAlertes.jsx` | liste des alertes, filtre décision, recherche, rafraîchie toutes les 10 s |
| `/alertes/:id` | `src/pages/DetailAlerte.jsx` | détail d'une alerte (clic sur une ligne de la liste), avec la carte « Suivi » (`src/components/SuiviAlerte.jsx`) pour changer le statut |
| `/statistiques` | `src/pages/Statistiques.jsx` | chiffres sur 7, 30 ou 90 jours (`GET /stats`), maquette `04-statistiques.pdf` |
| autre | `src/pages/PageIntrouvable.jsx` | « Page introuvable » |

**Ajouter une page** : un fichier dans `src/pages/`, une `<Route>` dans `src/App.jsx`, et un `<NavLink>` dans l'en-tête si elle doit apparaître dans le menu.

## Règles métier

1. **Les valeurs de l'API ne se traduisent pas.** `bloquer`, `masquer`, `alerter`, `nouveau`, `en_cours`… restent telles quelles dans le code et dans les appels à l'API (elles viennent de `docs/format-evenement.md`). On ne traduit qu'à l'affichage.
2. **Tous les textes affichés pour ces valeurs sont dans `src/libelles.js`** (`LIBELLES_ACTION`, `LIBELLES_STATUT`, `LIBELLES_DETECTEUR`). Ne pas réécrire « Bloqué » ou « Faux positif » à la main dans une page : importer depuis ce fichier.
3. **Décisions (action)** : `bloquer` = la requête n'est pas partie, `masquer` = partie avec la donnée remplacée par des `****`, `alerter` = partie telle quelle, seulement signalée. Les événements `laisser` ne sont pas des alertes : l'API ne les renvoie pas dans `GET /alerts`.
4. **Statuts** : `nouveau` (mis par l'API à la réception), puis `en_cours`, `traite`, `faux_positif`, choisis par l'analyste avec les boutons de la carte « Suivi » (`modifierAlerte` dans `src/api.js` → `PATCH /alerts/:id`). La liste des boutons est `STATUTS_CHOISIS` dans `src/libelles.js`. Chaque changement est gardé dans l'historique (table `historique_statuts`), affiché sous les boutons, le plus récent en haut. Le proxy ne touche jamais au statut.
5. **La donnée sensible n'est jamais affichée en clair.** On affiche uniquement `extrait_masque` (200 caractères au plus, déjà masqué par le proxy). Il peut être vide quand c'est le modèle qui a repéré la donnée.
6. **Dates en UTC**, comme dans la base : `formaterDateCourte` (liste) et `formaterDateLongue` (détail) dans `src/libelles.js`. Ne pas convertir en heure locale, sinon la liste et la base ne correspondent plus.
7. **Score** entre 0 et 1, affiché avec une virgule (`0,95`) via `formaterScore`.
8. **Rafraîchissement** : la liste redemande les alertes toutes les 10 s, et s'arrête quand l'onglet est caché.

## Conventions de code

- **Tous les appels à l'API passent par `src/api.js`** (jamais de `fetch` dans une page). Une erreur de l'API arrive en `ErreurApi` avec son code (`e.statut === 404` → « introuvable »).
- **Couleurs de la charte** en variables dans `src/index.css` : `--bleu-nuit`, `--turquoise`, `--rouge-alerte`, `--texte-secondaire`, `--fond`, `--bordure`. Pas de couleur codée en dur pour ces teintes.
- **Couleur des décisions** : bloquer = rouge, masquer = turquoise, alerter = gris (classes `badge badge-bloquer`, `badge-masquer`, `badge-alerter`).
- **Classes communes** dans `src/index.css`, à réutiliser plutôt que recopier : `.carte` (bloc blanc, avec `h2` en titre), `.badge`, `.bouton` / `.bouton-principal`, `.message` + `.message-erreur` / `.message-info`, `.discret` (texte gris), `.mono` (chiffres alignés).
- **Le CSS d'une page reste dans son fichier** (`MaPage.css`) et ses sélecteurs commencent par une classe de la page (ex. `.tableau-cadre table`), pour ne pas déborder sur les autres pages.
- Noms en français, comme le reste du projet.
- Avant de pousser : `npm run lint` et `npm run build` sans erreur.