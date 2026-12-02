# Démo de bout en bout : ChatGPT → proxy → API → page des alertes

But : coller un IBAN dans ChatGPT et voir l'alerte apparaître dans le tableau de bord en moins de 10 s.
Tout tourne sur **un seul PC Windows**.

Démo réussie le 02/12/2026 (séance 3), sur le PC de Fati, avec XAMPP à la place de Docker.

**L'alerte arrive dans la liste** (première ligne, poste DESKTOP-ONN0C9A) :

![Alerte IBAN reçue dans la liste des alertes](demo-alerte.png)

**Clic sur la ligne : le détail de l'alerte**, avec l'IBAN masqué :

![Détail de l'alerte IBAN](demo-detail.png)

## Ce qu'il faut sur le PC

- **Git** et le dépôt cloné
- **Node.js** 20 ou plus (`node -v`)
- **XAMPP** (pour MySQL/MariaDB et phpMyAdmin)
- **mitmproxy** + **Firefox** réglés comme dans `docs/proxy-installation-windows.md` (proxy `127.0.0.1:8080` et certificat importé dans Firefox)

> Docker marche aussi (`docker compose up`, voir `docs/api.md`), mais son installation demande les droits administrateur. Sans Docker, on utilise XAMPP.

## 1. La base de données (une seule fois)

1. Ouvrir le **XAMPP Control Panel** → **Start** sur **MySQL** (et sur **Apache** pour phpMyAdmin).
2. Ouvrir `http://localhost/phpmyadmin` → onglet **SQL** → coller et **Exécuter** :

```sql
CREATE DATABASE IF NOT EXISTS cybersentinel CHARACTER SET utf8mb4;
GRANT ALL ON cybersentinel.* TO 'cybersentinel'@'localhost' IDENTIFIED BY 'cybersentinel';
GRANT ALL ON cybersentinel.* TO 'cybersentinel'@'127.0.0.1' IDENTIFIED BY 'cybersentinel';
```

3. Cliquer sur la base **cybersentinel** à gauche → onglet **Importer** → choisir `backend/db/init.sql` → **Importer**.
   4 tables apparaissent : `evenements`, `historique_statuts`, `postes`, `regles`.

Les fois suivantes : juste **Start** sur MySQL dans XAMPP.

> Base créée avant le 02/12/2026 (une seule table `evenements`) : supprimer la table `evenements` dans phpMyAdmin, puis réimporter `backend/db/init.sql`. Détails dans `docs/base-de-donnees.md`.

## 2. L'API (terminal 1)

PowerShell, depuis la racine du dépôt :

```powershell
cd backend
npm install
$env:DB_HOST="127.0.0.1"
npm start
```

- `npm install` : seulement la première fois.
- `DB_HOST=127.0.0.1` est obligatoire avec XAMPP : avec `localhost`, Node essaie l'IPv6 et ne trouve pas la base.
- L'API écoute sur `http://localhost:3000`. Vérification : `http://localhost:3000/health` doit répondre `{"statut":"ok","base":"ok"}`.

## 3. Le tableau de bord (terminal 2)

```powershell
cd frontend
npm install
npm run dev
```

Ouvrir `http://localhost:5173` (dans **Chrome** ou **Edge**, pas dans le Firefox branché sur le proxy).

## 4. Le proxy (terminal 3)

Depuis la **racine du dépôt** :

```powershell
mitmweb --set http2=false -s proxy/cybersentinel.py
```

- Le proxy envoie chaque alerte à l'API (`http://localhost:3000`, option `cs_api`).
  Si l'API est arrêtée, il garde les alertes dans `logs/evenements.jsonl`.
- Pour bloquer vraiment les requêtes : ajouter `--set cs_bloquer=true`.

> Tant que la PR de la branche `cyber` n'est pas fusionnée, c'est la version de `proxy/cybersentinel.py` de la branche `cyber` qui envoie à l'API.

## 5. Le test

1. Dans **Firefox** (branché sur le proxy), ouvrir `https://chatgpt.com`.
2. Envoyer : `Peux-tu vérifier ce virement vers FR78 1009 6180 0409 4909 3295 718 ?`
   (IBAN de test généré. Ne pas utiliser `FR76 3000 6000 0112 3456 7890 189` : c'est l'exemple public de la documentation, les règles l'ignorent exprès.)
3. Dans le terminal du proxy : une ligne `[CyberSentinel]` signale l'IBAN.
4. Dans le tableau de bord : l'alerte **IBAN · chatgpt.com · Bloqué** arrive en moins de 10 s (la page se rafraîchit toute seule).
   Un clic sur la ligne ouvre le détail.

## En cas de problème

| Symptôme | Cause probable |
|---|---|
| Bandeau rouge « Impossible de joindre l'API » | L'API n'est pas lancée (terminal 1) |
| L'API s'arrête avec `ECONNREFUSED ::1:3306` | `$env:DB_HOST="127.0.0.1"` oublié |
| L'API dit `Access denied` | Utilisateur MySQL pas créé (étape 1) |
| `Failed to resolve import "react-router-dom"` | `npm install` oublié dans `frontend/` |
| ChatGPT ne charge pas dans Firefox | Certificat mitmproxy pas importé (`docs/proxy-installation-windows.md`) |
| Rien dans le terminal du proxy | Firefox n'est pas réglé sur `127.0.0.1:8080` |
| Alerte dans le proxy mais pas dans la page | Proxy sans envoi à l'API (ancienne version) : regarder `logs/evenements.jsonl` |
