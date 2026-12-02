<#
.SYNOPSIS
    CyberSentinel · installe l'agent (le proxy) sur un poste Windows (carte Livraison · 02, #114).

.DESCRIPTION
    1. installe mitmproxy s'il manque (winget) ;
    2. génère le certificat de mitmproxy ;
    3. règle Firefox (et seulement Firefox) par une stratégie d'entreprise
       (policies.json) : proxy 127.0.0.1:8080 + certificat de mitmproxy.
       Windows et les autres navigateurs ne sont pas touchés ;
    4. lance l'agent (mitmdump + proxy/cybersentinel.py) qui envoie les alertes
       au serveur, et le relance à chaque ouverture de session.

    Tout est réversible avec -Desinstaller.

.PARAMETER Serveur
    Adresse de l'API CyberSentinel, ex. http://192.168.1.20:3000

.PARAMETER Bloquer
    Bloquer (403) les requêtes qui contiennent une donnée « bloquer » (IBAN, carte…)
    au lieu de les masquer.

.PARAMETER Desinstaller
    Arrête l'agent et remet Firefox comme avant.

.PARAMETER Lancer
    Lance seulement l'agent (utilisé au démarrage de la session, pas besoin d'être administrateur).

.EXAMPLE
    # PowerShell en administrateur, à la racine du dépôt :
    powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Serveur http://192.168.1.20:3000

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Desinstaller
#>
param(
    [string]$Serveur = "http://localhost:3000",
    [switch]$Bloquer,
    [switch]$Desinstaller,
    [switch]$Lancer
)

$ErrorActionPreference = "Stop"

$Racine      = Split-Path -Parent $PSScriptRoot                 # racine du dépôt
$Addon       = Join-Path $Racine "proxy\cybersentinel.py"
$Logs        = Join-Path $Racine "logs"
$Certificat  = Join-Path $env:USERPROFILE ".mitmproxy\mitmproxy-ca-cert.pem"
$Raccourci   = Join-Path ([Environment]::GetFolderPath("Startup")) "CyberSentinel agent.lnk"
$Marque      = "CyberSentinel"                                  # pour reconnaître ce que l'on a ajouté

function Etape($texte)  { Write-Host "`n== $texte" -ForegroundColor Cyan }
function Ok($texte)     { Write-Host "   OK  $texte" -ForegroundColor Green }
function Alerte($texte) { Write-Host "   !!  $texte" -ForegroundColor Yellow }

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return (New-Object Security.Principal.WindowsPrincipal $id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-Mitmdump {
    $commande = Get-Command mitmdump -ErrorAction SilentlyContinue
    if ($commande) { return $commande.Source }
    foreach ($chemin in @("$env:ProgramFiles\mitmproxy\bin\mitmdump.exe",
                          "${env:ProgramFiles(x86)}\mitmproxy\bin\mitmdump.exe",
                          "$env:LOCALAPPDATA\Programs\mitmproxy\bin\mitmdump.exe")) {
        if ($chemin -and (Test-Path $chemin)) { return $chemin }
    }
    return $null
}

function Get-DossierFirefox {
    foreach ($chemin in @("$env:ProgramFiles\Mozilla Firefox", "${env:ProgramFiles(x86)}\Mozilla Firefox")) {
        if ($chemin -and (Test-Path (Join-Path $chemin "firefox.exe"))) { return $chemin }
    }
    return $null
}

function Write-Utf8SansBom($chemin, $texte) {
    [IO.File]::WriteAllText($chemin, $texte, (New-Object Text.UTF8Encoding $false))
}

function Stop-Agent {
    $processus = Get-CimInstance Win32_Process -Filter "Name = 'mitmdump.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*cybersentinel.py*" }
    foreach ($p in $processus) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    return @($processus).Count
}

function Start-Agent {
    $mitmdump = Get-Mitmdump
    if (-not $mitmdump) { throw "mitmdump introuvable : lancer d'abord l'installation (sans -Lancer)." }
    $null = Stop-Agent  # jamais deux agents sur le port 8080
    New-Item -ItemType Directory -Force -Path $Logs | Out-Null
    $arguments = @("--listen-host", "127.0.0.1", "--set", "http2=false",
                   "-s", "`"$Addon`"", "--set", "cs_api=$Serveur")
    if ($Bloquer) { $arguments += @("--set", "cs_bloquer=true") }
    $env:PYTHONIOENCODING = "utf-8"  # les « » et accents du journal, même redirigé dans un fichier
    Start-Process -FilePath $mitmdump -ArgumentList $arguments -WorkingDirectory $Racine -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Logs "agent.log") -RedirectStandardError (Join-Path $Logs "agent-erreurs.log")
    Start-Sleep -Seconds 3
    if (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue) {
        Ok "agent lancé sur 127.0.0.1:8080, alertes envoyées à $Serveur (journal : logs\agent.log)"
    } else {
        Alerte "l'agent ne répond pas sur le port 8080 : voir logs\agent-erreurs.log"
    }
}

# ---------------------------------------------------------------------
# -Lancer : démarrage de session (raccourci du dossier Démarrage)
# ---------------------------------------------------------------------
if ($Lancer) {
    Start-Agent
    exit 0
}

if (-not (Test-Admin)) {
    Write-Host "Ce script modifie la configuration de Firefox pour tous les utilisateurs :" -ForegroundColor Red
    Write-Host "ouvrir PowerShell en administrateur (clic droit > Exécuter en tant qu'administrateur)." -ForegroundColor Red
    exit 1
}

$Firefox = Get-DossierFirefox
$Distribution = if ($Firefox) { Join-Path $Firefox "distribution" } else { $null }
$Politiques = if ($Distribution) { Join-Path $Distribution "policies.json" } else { $null }
$Sauvegarde = if ($Politiques) { "$Politiques.avant-cybersentinel" } else { $null }

# ---------------------------------------------------------------------
# -Desinstaller : tout remettre comme avant
# ---------------------------------------------------------------------
if ($Desinstaller) {
    Etape "Arrêt de l'agent"
    Ok "$(Stop-Agent) agent(s) arrêté(s)"
    if (Test-Path $Raccourci) { Remove-Item $Raccourci; Ok "lancement au démarrage supprimé" }

    Etape "Firefox"
    if ($Politiques -and (Test-Path $Sauvegarde)) {
        Move-Item -Force $Sauvegarde $Politiques
        Ok "policies.json d'origine remis en place"
    } elseif ($Politiques -and (Test-Path $Politiques) -and ((Get-Content $Politiques -Raw) -match $Marque)) {
        Remove-Item $Politiques
        Ok "policies.json de CyberSentinel supprimé"
    } else {
        Ok "rien à retirer"
    }
    Alerte "redémarrer Firefox. Si « mitmproxy » est encore dans Paramètres > Certificats > Autorités, le supprimer."
    Write-Host "`nmitmproxy reste installé (le retirer : winget uninstall mitmproxy.mitmproxy)."
    exit 0
}

# ---------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------
Write-Host "CyberSentinel · installation de l'agent sur $env:COMPUTERNAME" -ForegroundColor Cyan
if (-not (Test-Path $Addon)) { throw "proxy\cybersentinel.py introuvable : lancer le script depuis le dépôt projet_ydays." }
if (-not $Firefox) { throw "Firefox introuvable (Program Files). L'installer d'abord : winget install Mozilla.Firefox" }

Etape "1/5 mitmproxy"
if (Get-Mitmdump) {
    Ok "déjà installé : $(Get-Mitmdump)"
} else {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget absent : installer mitmproxy à la main depuis https://mitmproxy.org puis relancer."
    }
    winget install --id mitmproxy.mitmproxy -e --accept-source-agreements --accept-package-agreements
    if (-not (Get-Mitmdump)) { throw "mitmproxy installé mais mitmdump introuvable : ouvrir un nouveau PowerShell et relancer." }
    Ok "installé : $(Get-Mitmdump)"
}

Etape "2/5 Certificat de mitmproxy"
if (-not (Test-Path $Certificat)) {
    # mitmproxy crée son certificat au premier lancement
    $p = Start-Process -FilePath (Get-Mitmdump) -ArgumentList @("--listen-port", "18080") -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 30 -and -not (Test-Path $Certificat); $i++) { Start-Sleep -Milliseconds 500 }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
}
if (-not (Test-Path $Certificat)) { throw "certificat non créé : $Certificat" }
Ok $Certificat

Etape "3/5 Firefox : proxy + certificat (stratégie policies.json, Firefox seulement)"
New-Item -ItemType Directory -Force -Path $Distribution | Out-Null
$config = [pscustomobject]@{ policies = [pscustomobject]@{} }
if (Test-Path $Politiques) {
    $existant = Get-Content $Politiques -Raw
    if ($existant -notmatch $Marque -and -not (Test-Path $Sauvegarde)) {
        Copy-Item $Politiques $Sauvegarde
        Ok "policies.json existant sauvegardé (remis en place par -Desinstaller)"
    }
    $config = $existant | ConvertFrom-Json
    if (-not $config.policies) { $config | Add-Member -Force policies ([pscustomobject]@{}) }
}
$config.policies | Add-Member -Force Proxy ([pscustomobject]@{
    Mode = "manual"; HTTPProxy = "127.0.0.1:8080"; UseHTTPProxyForAllProtocols = $true
    Passthrough = "localhost, 127.0.0.1"; Locked = $false
})
$config.policies | Add-Member -Force Certificates ([pscustomobject]@{ Install = @($Certificat) })
$config | Add-Member -Force _installe_par "$Marque (scripts/installer-poste.ps1) : retirer avec -Desinstaller"
Write-Utf8SansBom $Politiques ($config | ConvertTo-Json -Depth 10)
Ok "$Politiques"
if (Get-Process firefox -ErrorAction SilentlyContinue) { Alerte "Firefox est ouvert : le fermer puis le rouvrir pour appliquer le réglage." }

Etape "4/5 Serveur CyberSentinel"
try {
    $sante = Invoke-RestMethod -Uri "$($Serveur.TrimEnd('/'))/health" -TimeoutSec 3
    Ok "$Serveur répond ($($sante.statut), base : $($sante.base))"
} catch {
    Alerte "$Serveur ne répond pas pour l'instant : les alertes seront gardées dans logs\evenements.jsonl et envoyées quand il répondra."
}

Etape "5/5 Agent"
$coquille = New-Object -ComObject WScript.Shell
$lien = $coquille.CreateShortcut($Raccourci)
$lien.TargetPath = "powershell.exe"
$options = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Lancer -Serveur $Serveur"
if ($Bloquer) { $options += " -Bloquer" }
$lien.Arguments = $options
$lien.WorkingDirectory = $Racine
$lien.Save()
Ok "relancé à chaque ouverture de session ($Raccourci)"
Start-Agent

Write-Host "`nTerminé. Test : rouvrir Firefox, coller un IBAN dans ChatGPT ; l'alerte apparaît sur le serveur." -ForegroundColor Green
Write-Host "Désinstaller : powershell -ExecutionPolicy Bypass -File scripts\installer-poste.ps1 -Desinstaller"
