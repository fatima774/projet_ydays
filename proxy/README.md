# proxy/

Le proxy (mitmproxy) intercepte le trafic des PC de test vers les sites d'IA et, plus tard, vers les registres de paquets (PyPI, npm).

- `cybersentinel.py` : addon du module M1. Il lit la liste des sites dans `rules/sites_ia.yaml` (domaines, chemins, méthode d'extraction), extrait le prompt selon le format de chaque site, appelle `detect()` et écrit un événement par donnée sensible dans `logs/evenements.jsonl` (format de `docs/format-evenement.md`). Les données sont masquées avant tout affichage ou écriture.

## Lancer

Depuis la racine du dépôt, avec Firefox réglé sur le proxy `127.0.0.1:8080` (voir `docs/proxy-installation-windows.md`) :

```
mitmweb --set http2=false -s proxy/cybersentinel.py
```

**Masquage avant envoi (#79) :** dans la requête qui part vers l'IA, chaque donnée dont l'action est « masquer » (e-mail, téléphone, mot de passe, adresse, date de naissance, pièce d'identité) est remplacée par une étiquette : `[EMAIL]`, `[TELEPHONE]`… L'IA reçoit le prompt sans la donnée et répond quand même. Sans `cs_bloquer=true`, les données « bloquer » (IBAN, carte, NIR, clé d'API) sont masquées elles aussi (`[IBAN]`…) au lieu de partir en clair. Les données « alerter » (SIRET) ne sont pas touchées. Pour voir la requête d'origine (ex. comparer pendant la démo) : `--set cs_masquer=false`. L'événement (journal, `logs/evenements.jsonl`, API) porte l'action **appliquée** : `bloquer` (403), `masquer` (requête réécrite) ou `alerter` (partie telle quelle) ; l'action prévue par la règle est rappelée dans `explication` si elle diffère. Formats réécrits : formulaire (ChatGPT sans compte), JSON (Mistral, Copilot, API), texte brut (ChatGPT connecté, en secours), protobuf (Claude) et protobuf en base64 (Gemini, #80). En protobuf, la longueur de chaque texte est écrite devant lui : la donnée y est remplacée par un texte **de même taille** (`[IBAN]***…`), sinon le message serait cassé. Tests : `python proxy/test_masquage.py` (Python avec `pip install mitmproxy pyyaml`).

Pour bloquer vraiment les requêtes dont l'action est « bloquer » (réponse 403) :

```
mitmweb --set http2=false -s proxy/cybersentinel.py --set cs_bloquer=true
```
Les événements sont envoyés à l'API (`POST /events`, par défaut `http://localhost:3000`). Si l'API tourne sur un autre PC :

```
mitmweb --set http2=false -s proxy/cybersentinel.py --set cs_bloquer=true --set cs_api=http://<IP du PC>:3000
```

Si l'API ne répond pas, le proxy continue et garde les événements dans `logs/evenements.jsonl`. Ils sont renvoyés automatiquement dès que l'API répond (à la requête suivante ou au redémarrage du proxy), sans doublon : l'id de chaque événement enregistré par l'API est noté dans `logs/envoyes.txt` (ceux qu'elle refuse comme invalides, dans `logs/refuses.txt`). Supprimer `envoyes.txt` n'est pas grave : l'API répond 409 pour ceux qu'elle a déjà, et ils ne sont pas dupliqués. `--set cs_api=` désactive l'envoi. Tests : `python proxy/test_renvoi.py`.

**Seulement les IA (`cs_seulement_ia`, activé par défaut) :** une connexion HTTPS vers un site qui n'est pas dans `rules/sites_ia.yaml` n'est pas déchiffrée, elle passe telle quelle. Pour capturer un nouveau site dans mitmweb : `--set cs_seulement_ia=false`. Installer l'agent sur un poste (tous les navigateurs) : `docs/installation-poste.md`.

## Documents liés

- `docs/captures-sites-ia.md` : où passe le prompt sur chaque site.
- `rules/sites_ia.yaml` : liste des sites surveillés et méthode d'extraction.
- `docs/detect.md` : interface de `detect()`.

**Responsables :** Arno (proxy, captures), Nolan (branchement de la détection).

**Ajouter ou corriger un site :** modifier `rules/sites_ia.yaml` (pas le code). Au démarrage, l'addon affiche la liste des sites surveillés ; un site sans `chemins` n'est pas surveillé.

**À venir :** contrôler les pip install / npm install (module 2).
