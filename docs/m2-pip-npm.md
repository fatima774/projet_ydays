# Module 2 : ce que le proxy voit quand on installe un paquet

Responsable : Kiliann (binôme : Arno) · Carte #13 et issue #88 (bonus)

Ce document liste les adresses qu'appellent `pip` et `npm` lors d'une installation. Le module M2 s'appuie dessus : une règle M2 ne regarde que les requêtes vers ces adresses.

## Comment on a relevé ces adresses

- Proxy : `mitmdump` (mitmproxy 12.3.1) avec un petit addon qui écrit chaque requête (méthode, hôte, chemin) dans un fichier.
- `pip download` et `npm pack` ont été lancés en passant par ce proxy, avec le certificat mitmproxy comme autorité de confiance (`PIP_CERT`, `NODE_EXTRA_CA_CERTS`).
- Date du relevé : 2 décembre 2026.
- Paquets testés : `requests==2.32.3` (avec ses dépendances : `charset-normalizer`, `idna`, `urllib3`, `certifi`) pour pip, et `is-number@7.0.0` pour npm.

Piège rencontré : `pypi.org`, `files.pythonhosted.org` et `registry.npmjs.org` sont dans la liste `no_proxy` de l'environnement. Sans la désactiver, les requêtes ne passent pas par le proxy et rien n'est relevé. Sur le PC de test, il faudra vérifier la même chose.

## Adresses pip (PyPI)

| Adresse | Rôle | Ce que M2 peut en tirer |
| --- | --- | --- |
| `https://pypi.org/simple/<nom>/` | Liste des versions et des fichiers du paquet | Interroger ce chemin revient à demander si le paquet existe (M2-04) |
| `https://files.pythonhosted.org/packages/...whl` | Téléchargement de l'archive du paquet | Ce qui est installé réellement |
| `https://files.pythonhosted.org/packages/...whl.metadata` | Métadonnées seules, demandées pour résoudre les dépendances | Pip le demande avant de télécharger l'archive |

Observé : pour `requests`, pip appelle `pypi.org/simple/` pour chaque paquet de la chaîne (`requests`, `charset-normalizer`, `idna`, `urllib3`, `certifi`), puis télécharge chaque `.whl` et son `.metadata`.

Pour M2, l'adresse à surveiller est `pypi.org/simple/<nom>/` : elle contient le nom du paquet demandé et permet de savoir s'il existe. Les données utiles aux règles (date de première publication, nombre de versions) viennent de l'API JSON `https://pypi.org/pypi/<nom>/json`, que pip n'appelle pas : le script `rules/m2_check.py` l'interroge directement.

## Adresses npm

| Adresse | Rôle | Ce que M2 peut en tirer |
| --- | --- | --- |
| `https://registry.npmjs.org/<nom>` | Métadonnées du paquet (toutes les versions) | Existence du paquet, date de publication |
| `https://registry.npmjs.org/<nom>/-/<nom>-<version>.tgz` | Archive installée | Contenu réellement installé |
| `https://registry.npmjs.org/npm` | Vérification faite par npm lui-même | Pas lié à un paquet installé : à ignorer |

## À retenir pour les règles M2

- Un nom demandé à `pypi.org/simple/<nom>/` ou à `registry.npmjs.org/<nom>` est le paquet qu'on installe : c'est le point de contrôle.
- Une réponse 404 sur ces adresses signifie qu'il n'existe pas (M2-04).
- Les données de téléchargements mensuels (M2-02) ne viennent pas de ces adresses : elles demandent `pypistats.org`, qui n'a pas répondu pendant ce relevé.
- Avec le certificat mitmproxy installé, le proxy déchiffre ces requêtes et voit donc le nom et la version demandés. Le contenu binaire de l'archive, lui, n'est pas analysé par M2 à ce stade.

## Test à refaire sur le PC de test (Windows)

Le relevé ci-dessus a été fait dans l'environnement de développement, pas sur le PC de test. Ce test sert à confirmer que les mêmes adresses apparaissent sur un vrai poste Windows, avec le proxy de `proxy-installation-windows.md`.

Prérequis : mitmproxy lancé avec `mitmweb --set http2=false` (écoute sur `127.0.0.1:8080`), Python 3.12+ installé, et le certificat `%USERPROFILE%\.mitmproxy\mitmproxy-ca-cert.pem` présent.

Dans un PowerShell :

```powershell
# pip : forcer le proxy et désactiver le contournement (no_proxy)
$env:NO_PROXY = ""
$env:no_proxy = ""
$env:PIP_CERT = "$env:USERPROFILE\.mitmproxy\mitmproxy-ca-cert.pem"
mkdir $env:TEMP\m2-pip -Force
python -m pip download --no-cache-dir --proxy http://127.0.0.1:8080 -d $env:TEMP\m2-pip requests==2.32.3

# npm : même principe, avec le certificat de mitmproxy pour Node
$env:npm_config_noproxy = ""
$env:npm_config_https_proxy = "http://127.0.0.1:8080"
$env:NODE_EXTRA_CA_CERTS = "$env:USERPROFILE\.mitmproxy\mitmproxy-ca-cert.pem"
mkdir $env:TEMP\m2-npm -Force
npm pack is-number@7.0.0 --cache $env:TEMP\m2-npm-cache --pack-destination $env:TEMP\m2-npm
```

Dans mitmweb, filtre : `~d pypi.org | ~d files.pythonhosted.org | ~d registry.npmjs.org`.

Ce qu'on attend : les mêmes adresses que dans les tableaux ci-dessus. Si une adresse manque, c'est souvent `no_proxy` (la commande ne passe pas par le proxy) ou un certificat non reconnu (`self-signed certificate` ou `certificate verify failed` dans la sortie de la commande).

### Résultat (à compléter après le test)

| Date | Poste | Adresses vues dans mitmweb | Écarts avec le relevé |
| --- | --- | --- | --- |
| à remplir | PC de test | à remplir | à remplir |
