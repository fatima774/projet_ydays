# Installer l'agent CyberSentinel sur un poste Windows

Carte Livraison · 02 (#114). Architecture visée : un **serveur** (Docker : MySQL + API + tableau de bord)
et, sur chaque poste surveillé, l'**agent** : le proxy (mitmproxy + `proxy/cybersentinel.py`) qui envoie
les alertes au serveur (`cs_api`).

## Ce que fait le script

`scripts/installer-poste.ps1` :

1. installe mitmproxy s'il manque (`winget install mitmproxy.mitmproxy`) ;
2. génère le certificat de mitmproxy (`%USERPROFILE%\.mitmproxy\mitmproxy-ca-cert.pem`) ;
3. règle **Firefox seulement** avec une stratégie d'entreprise (`C:\Program Files\Mozilla Firefox\distribution\policies.json`) :
   proxy `127.0.0.1:8080` et certificat de mitmproxy. Windows, Edge et Chrome ne sont pas touchés
   (règle de `docs/proxy-installation-windows.md` : le certificat n'est jamais installé dans Windows) ;
4. vérifie que le serveur répond (`GET /health`) ;
5. lance l'agent en arrière-plan (`mitmdump`, sans interface web) et le relance à chaque ouverture de session
   (raccourci dans le dossier Démarrage).

## Installer

Prérequis : Firefox installé, le dépôt cloné sur le poste, l'adresse du serveur (ex. `http://192.168.1.20:3000`).

1. Ouvrir **PowerShell en administrateur** (clic droit > Exécuter en tant qu'administrateur).
2. Aller à la racine du dépôt, puis :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Serveur http://192.168.1.20:3000
```

Option `-Bloquer` : les requêtes avec une donnée « bloquer » (IBAN, carte…) reçoivent un 403 au lieu d'être masquées.

3. Fermer et rouvrir Firefox.

**Vérifier :** dans Firefox, ChatGPT sans compte, envoyer
« Rédige un mail avec l'IBAN FR78 1009 6180 0409 4909 3295 718 ». ChatGPT répond avec `[IBAN]`,
et l'alerte apparaît dans le tableau de bord du serveur. Journal de l'agent : `logs\agent.log`.

Si le serveur est éteint, rien n'est perdu : les alertes restent dans `logs\evenements.jsonl` et partent
quand il répond (#124).

## Désinstaller

```powershell
powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Desinstaller
```

Arrête l'agent, supprime le lancement au démarrage, remet le `policies.json` d'origine de Firefox
(ou le supprime s'il n'y en avait pas). Redémarrer Firefox ; si « mitmproxy » apparaît encore dans
Paramètres > Vie privée et sécurité > Certificats > Autorités, le supprimer à la main.
mitmproxy reste installé (`winget uninstall mitmproxy.mitmproxy` pour le retirer).

**Fin du projet (RGPD, `docs/rgpd.md`) :** `-Desinstaller` ne supprime pas l'autorité de certification
de mitmproxy. Sa **clé privée** reste dans `%USERPROFILE%\.mitmproxy\` : quiconque la récupère peut
intercepter le HTTPS d'un navigateur qui lui fait confiance. Après la désinstallation, supprimer ce dossier
à la main (`Remove-Item -Recurse $env:USERPROFILE\.mitmproxy`) et vérifier que « mitmproxy » n'est plus
dans les autorités de Firefox.

## Limites

- Ne couvre que **Firefox**. Un utilisateur qui passe par Edge ou Chrome n'est pas surveillé.
- L'installation demande les droits administrateur (le réglage de Firefox est dans Program Files).
- Si l'administrateur n'est pas l'utilisateur du poste, le certificat est créé dans le profil de
  l'administrateur : lancer le script depuis la session de l'utilisateur, en « Exécuter en tant qu'administrateur ».
- **Si l'agent s'arrête, Firefox n'a plus Internet** : la stratégie lui impose le proxy `127.0.0.1:8080`.
  Relancer l'agent (`scripts\installer-poste.ps1 -Lancer`) ou désinstaller. Voir `logs\agent-erreurs.log`.
- Pendant une démo, on peut garder `mitmweb` pour montrer les requêtes : désinstaller l'agent ou l'arrêter
  avant (un seul programme peut écouter sur le port 8080).
