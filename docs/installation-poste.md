# Installer l'agent CyberSentinel sur un poste Windows

Carte Livraison · 02 (#114). Architecture visée : un **serveur** (Docker : MySQL + API + tableau de bord)
et, sur chaque poste surveillé, l'**agent** : le proxy (mitmproxy + `proxy/cybersentinel.py`) qui envoie
les alertes au serveur (`cs_api`).

## En une phrase

Le script branche **tous les navigateurs** du poste (Chrome, Edge, Firefox, Brave, Opera…) sur l'agent.
L'agent ne lit que ce qui part vers les IA de `rules/sites_ia.yaml` ; tout le reste (banque, messagerie,
mises à jour…) passe sans être lu.

## Ce que fait le script

`scripts/installer-poste.ps1` :

1. installe mitmproxy s'il manque (`winget install mitmproxy.mitmproxy`) ;
2. lance l'agent en arrière-plan (`mitmdump`, sans fenêtre) et le relance à chaque ouverture de session.
   Il est lancé **avant** de toucher au proxy : si l'agent ne démarre pas, rien n'est modifié ;
3. met le certificat de mitmproxy dans le magasin de certificats de Windows (utilisé par Chrome, Edge…) ;
4. règle le **proxy de Windows** sur `127.0.0.1:8080`, sauf pour `localhost`, `127.0.0.1` et l'adresse
   du serveur (sinon les alertes repasseraient par l'agent). Les anciens réglages sont sauvegardés ;
5. dit à Firefox, qui a ses propres réglages, de suivre ceux de Windows (stratégie `policies.json` :
   proxy « système » et certificats de Windows).

**En entreprise**, les points 3 à 5 sont faits par l'équipe informatique avec une **GPO** (ou Intune) :
certificat déployé sur tous les postes, proxy imposé, Firefox réglé par la même stratégie. Le script
fait la même chose sur un poste seul, pour la démo.

**Pourquoi tous les navigateurs marchent avec le même proxy :** `rules/sites_ia.yaml` reconnaît une IA
par son adresse (domaine + chemin) et le format de la requête, qui sont les mêmes quel que soit le
navigateur. Chrome et Edge n'utilisent pas QUIC (HTTP/3) quand un proxy est réglé : tout passe bien par l'agent.

## Installer

Prérequis : le dépôt cloné sur le poste, l'adresse du serveur (ex. `http://192.168.1.20:3000`),
**mitmweb fermé** (un seul programme peut écouter sur le port 8080).

1. Ouvrir **PowerShell en administrateur** (clic droit > Exécuter en tant qu'administrateur).
2. Aller à la racine du dépôt, puis :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Serveur http://192.168.1.20:3000
```

Option `-Bloquer` : les requêtes avec une donnée « bloquer » (IBAN, carte…) reçoivent un 403 au lieu d'être masquées.

3. Fermer et rouvrir les navigateurs.

**Vérifier :** dans Chrome (puis Edge, Firefox), ChatGPT sans compte, envoyer
« Rédige un mail avec l'IBAN FR78 1009 6180 0409 4909 3295 718 ». ChatGPT répond avec `[IBAN]`,
et l'alerte apparaît dans le tableau de bord du serveur. Journal de l'agent : `logs\agent.log`.
Un autre site (ex. une banque) doit s'afficher normalement, avec son vrai certificat (cadenas > certificat :
émis par la banque, pas par « mitmproxy »).

Si le serveur est éteint, rien n'est perdu : les alertes restent dans `logs\evenements.jsonl` et partent
quand il répond (#124).

## Désinstaller

```powershell
powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Desinstaller
```

Remet le proxy de Windows comme avant (en premier), arrête l'agent, supprime le lancement à l'ouverture
de session, retire le certificat de mitmproxy du magasin Windows et remet le `policies.json` d'origine
de Firefox. mitmproxy reste installé (`winget uninstall mitmproxy.mitmproxy` pour le retirer).

## À savoir

- **Si l'agent s'arrête, les navigateurs n'ont plus Internet** (le proxy de Windows pointe vers lui).
  C'est voulu : sinon il suffirait de fermer l'agent pour ne plus être surveillé. Relancer l'agent :
  `powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Lancer -Serveur <adresse>`,
  ou tout retirer avec `-Desinstaller`.
- **Capturer un nouveau site** dans mitmweb : l'agent ne déchiffre que les IA connues. Arrêter l'agent,
  puis `mitmweb --set http2=false -s proxy/cybersentinel.py --set cs_seulement_ia=false`.
- Pas couvert : les applications qui ignorent le proxy de Windows (application ChatGPT de bureau,
  scripts Python, extensions qui ont leur propre connexion) et les téléphones. En entreprise,
  le pare-feu qui oblige tout le trafic à passer par le proxy règle ce cas.
- L'installation demande les droits administrateur (certificat pour tout le poste). Lancer le script
  depuis la session de l'utilisateur surveillé (« Exécuter en tant qu'administrateur »), car le proxy
  est réglé pour l'utilisateur courant.
