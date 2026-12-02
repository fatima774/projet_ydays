<#
.SYNOPSIS
    CyberSentinel · installe l'agent (le proxy) sur un poste Windows (carte Livraison · 02, #114).

.DESCRIPTION
    Couvre TOUS les navigateurs (Chrome, Edge, Firefox, Brave, Opera…) :
    1. installe mitmproxy s'il manque (winget) ;
    2. lance l'agent (mitmdump + proxy/cybersentinel.py) qui envoie les alertes au serveur,
       et le relance à chaque ouverture de session ;
    3. met le certificat de mitmproxy dans le magasin Windows (Chrome, Edge…) ;
    4. règle le proxy de Windows sur l'agent (127.0.0.1:8080), sauf pour localhost et le serveur ;
    5. dit à Firefox de suivre ces réglages Windows (policies.json).

    L'agent ne déchiffre QUE le trafic vers les IA de rules/sites_ia.yaml : banque, messagerie,
    mises à jour… passent sans être lus (option cs_seulement_ia de l'addon).

    En entreprise, ces réglages (proxy, certificat) sont poussés par GPO ou Intune ; ce script
    fait la même chose sur un poste seul (démo, VM).

    Tout est réversible avec -Desinstaller (les anciens réglages sont sauvegardés).

.PARAMETER Serveur
    Adresse de l'API CyberSentinel, ex. http://192.168.1.20:3000

.PARAMETER Bloquer
    Bloquer (403) les requêtes qui contiennent une donnée « bloquer » (IBAN, carte…) au lieu de les masquer.

.PARAMETER Desinstaller
    Arrête l'agent et remet le poste comme avant.

.PARAMETER Lancer
    Lance seulement l'agent (utilisé à l'ouverture de session, pas besoin d'être administrateur).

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

$Racine       = Split-Path -Parent $PSScriptRoot                 # racine du dépôt
$Addon        = Join-Path $Racine "proxy\cybersentinel.py"
$Logs         = Join-Path $Racine "logs"
$Raccourci    = Join-Path ([Environment]::GetFolderPath("Startup")) "CyberSentinel agent.lnk"
$DossierCS    = Join-Path $env:LOCALAPPDATA "CyberSentinel"
$Sauvegarde   = Join-Path $DossierCS "reglages-avant-installation.json"
$CleProxy     = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
$Marque       = "CyberSentinel"                                  # pour reconnaître ce que l'on a ajouté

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

function Test-Agent {
    return [bool](Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue)
}

function Get-ProcessusAgent {
    # mitmdump installé avec pip = un petit mitmdump.exe qui lance python.exe : on arrête les deux
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*mitm*" -and $_.CommandLine -like "*cybersentinel.py*" }
}

function Stop-Agent {
    $processus = @(Get-ProcessusAgent)
    foreach ($p in $processus) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 10 -and (Test-Agent); $i++) { Start-Sleep -Milliseconds 500 }  # le port se libère
    return $processus.Count
}

function Find-Certificat {
    # mitmproxy crée son certificat au premier démarrage : on l'attend jusqu'à 20 s.
    # .cer (Windows) sinon .pem (même certificat, accepté par Import-Certificate)
    $dossier = Join-Path $env:USERPROFILE ".mitmproxy"
    for ($i = 0; $i -lt 40; $i++) {
        foreach ($nom in @("mitmproxy-ca-cert.cer", "mitmproxy-ca-cert.pem")) {
            $chemin = Join-Path $dossier $nom
            if (Test-Path $chemin) { return $chemin }
        }
        Start-Sleep -Milliseconds 500
    }
    return $null
}

function Start-Agent {
    $mitmdump = Get-Mitmdump
    if (-not $mitmdump) { throw "mitmdump introuvable : lancer d'abord l'installation (sans -Lancer)." }
    $null = Stop-Agent  # relancer le script remplace l'agent déjà lancé (jamais deux sur le port 8080)
    if (Test-Agent) { throw "le port 8080 est pris par un autre programme (mitmweb ouvert ?) : le fermer puis relancer." }
    New-Item -ItemType Directory -Force -Path $Logs | Out-Null
    $arguments = @("--listen-host", "127.0.0.1", "--set", "http2=false",
                   "-s", "`"$Addon`"", "--set", "cs_api=$Serveur")
    if ($Bloquer) { $arguments += @("--set", "cs_bloquer=true") }
    $env:PYTHONIOENCODING = "utf-8"  # les « » et accents du journal, même redirigé dans un fichier
    Start-Process -FilePath $mitmdump -ArgumentList $arguments -WorkingDirectory $Racine -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Logs "agent.log") -RedirectStandardError (Join-Path $Logs "agent-erreurs.log")
    for ($i = 0; $i -lt 20 -and -not (Test-Agent); $i++) { Start-Sleep -Milliseconds 500 }
    if (Test-Agent) {
        Ok "agent lancé sur 127.0.0.1:8080, alertes envoyées à $Serveur (journal : logs\agent.log)"
        return $true
    }
    Alerte "l'agent ne répond pas sur le port 8080 : voir logs\agent-erreurs.log"
    return $false
}

# Prévenir Chrome, Edge… que le proxy de Windows a changé (sinon ils attendent un redémarrage)
function Update-ReglagesInternet {
    if (-not ("CS.WinInet" -as [type])) {
        Add-Type -Namespace CS -Name WinInet -MemberDefinition @"
[DllImport("wininet.dll", SetLastError = true)]
public static extern bool InternetSetOption(System.IntPtr hInternet, int dwOption, System.IntPtr lpBuffer, int dwBufferLength);
"@
    }
    $null = [CS.WinInet]::InternetSetOption([IntPtr]::Zero, 39, [IntPtr]::Zero, 0)  # SETTINGS_CHANGED
    $null = [CS.WinInet]::InternetSetOption([IntPtr]::Zero, 37, [IntPtr]::Zero, 0)  # REFRESH
}

function Get-ValeurProxy($nom) {
    $valeur = (Get-ItemProperty -Path $CleProxy -Name $nom -ErrorAction SilentlyContinue).$nom
    return $valeur
}

function Set-ValeurProxy($nom, $valeur, $type) {
    if ($null -eq $valeur) {
        Remove-ItemProperty -Path $CleProxy -Name $nom -ErrorAction SilentlyContinue
    } else {
        Set-ItemProperty -Path $CleProxy -Name $nom -Value $valeur -Type $type
    }
}

# ---------------------------------------------------------------------
# -Lancer : ouverture de session (raccourci du dossier Démarrage)
# ---------------------------------------------------------------------
if ($Lancer) {
    $null = Start-Agent
    exit 0
}

if (-not (Test-Admin)) {
    Write-Host "Ce script installe un certificat pour tout le poste :" -ForegroundColor Red
    Write-Host "ouvrir PowerShell en administrateur (clic droit > Exécuter en tant qu'administrateur)." -ForegroundColor Red
    exit 1
}

$Firefox    = Get-DossierFirefox
$Politiques = if ($Firefox) { Join-Path $Firefox "distribution\policies.json" } else { $null }
$PolAvant   = if ($Politiques) { "$Politiques.avant-cybersentinel" } else { $null }

# ---------------------------------------------------------------------
# -Desinstaller : tout remettre comme avant
# ---------------------------------------------------------------------
if ($Desinstaller) {
    Etape "Proxy de Windows (en premier : Internet remarche tout de suite)"
    if (Test-Path $Sauvegarde) {
        $avant = Get-Content $Sauvegarde -Raw | ConvertFrom-Json
        Set-ValeurProxy "ProxyEnable"   $avant.ProxyEnable   DWord
        Set-ValeurProxy "ProxyServer"   $avant.ProxyServer   String
        Set-ValeurProxy "ProxyOverride" $avant.ProxyOverride String
        Set-ValeurProxy "AutoConfigURL" $avant.AutoConfigURL String
        Ok "réglages d'avant l'installation remis"
    } else {
        Set-ValeurProxy "ProxyEnable" 0 DWord
        Alerte "pas de sauvegarde trouvée : proxy de Windows simplement désactivé"
    }
    Update-ReglagesInternet

    Etape "Agent"
    Ok "$(Stop-Agent) agent(s) arrêté(s)"
    if (Test-Path $Raccourci) { Remove-Item $Raccourci; Ok "lancement à l'ouverture de session supprimé" }

    Etape "Certificat de mitmproxy"
    $certificats = Get-ChildItem Cert:\LocalMachine\Root | Where-Object { $_.Subject -like "*mitmproxy*" }
    foreach ($c in $certificats) { Remove-Item -Path "Cert:\LocalMachine\Root\$($c.Thumbprint)" }
    Ok "$(@($certificats).Count) certificat(s) retiré(s) du magasin Windows"

    Etape "Firefox"
    if ($PolAvant -and (Test-Path $PolAvant)) {
        Move-Item -Force $PolAvant $Politiques
        Ok "policies.json d'origine remis en place"
    } elseif ($Politiques -and (Test-Path $Politiques) -and ((Get-Content $Politiques -Raw) -match $Marque)) {
        Remove-Item $Politiques
        Ok "policies.json de CyberSentinel supprimé"
    } else {
        Ok "rien à retirer"
    }

    if (Test-Path $Sauvegarde) { Remove-Item $Sauvegarde }
    Write-Host "`nTerminé : redémarrer les navigateurs. mitmproxy reste installé (le retirer : winget uninstall mitmproxy.mitmproxy)." -ForegroundColor Green
    exit 0
}

# ---------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------
Write-Host "CyberSentinel · installation de l'agent sur $env:COMPUTERNAME" -ForegroundColor Cyan
if (-not (Test-Path $Addon)) { throw "proxy\cybersentinel.py introuvable : lancer le script depuis le dépôt projet_ydays." }
$HoteServeur = ([Uri]$Serveur).Host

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

Etape "2/5 Agent (lancé AVANT de régler le proxy, pour ne jamais couper Internet)"
try {
    $sante = Invoke-RestMethod -Uri "$($Serveur.TrimEnd('/'))/health" -TimeoutSec 3
    Ok "serveur $Serveur joignable ($($sante.statut), base : $($sante.base))"
} catch {
    Alerte "$Serveur ne répond pas pour l'instant : les alertes seront gardées dans logs\evenements.jsonl et envoyées quand il répondra."
}
if (-not (Start-Agent)) { throw "agent non lancé : rien n'a été modifié sur le poste." }
$CertCer = Find-Certificat
if (-not $CertCer) {
    throw "certificat de mitmproxy introuvable dans $env:USERPROFILE\.mitmproxy après 20 s : voir logs\agent-erreurs.log"
}
$coquille = New-Object -ComObject WScript.Shell
$lien = $coquille.CreateShortcut($Raccourci)
$lien.TargetPath = "powershell.exe"
$options = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Lancer -Serveur $Serveur"
if ($Bloquer) { $options += " -Bloquer" }
$lien.Arguments = $options
$lien.WorkingDirectory = $Racine
$lien.Save()
Ok "relancé à chaque ouverture de session"

Etape "3/5 Certificat de mitmproxy dans Windows (Chrome, Edge…)"
$cert = Import-Certificate -FilePath $CertCer -CertStoreLocation Cert:\LocalMachine\Root
Ok "$($cert.Subject) ($($cert.Thumbprint))"

Etape "4/5 Proxy de Windows -> agent (127.0.0.1:8080)"
New-Item -ItemType Directory -Force -Path $DossierCS | Out-Null
if (-not (Test-Path $Sauvegarde)) {
    # une seule sauvegarde : relancer l'installation n'écrase pas les vrais réglages d'origine
    @{
        ProxyEnable   = Get-ValeurProxy "ProxyEnable"
        ProxyServer   = Get-ValeurProxy "ProxyServer"
        ProxyOverride = Get-ValeurProxy "ProxyOverride"
        AutoConfigURL = Get-ValeurProxy "AutoConfigURL"
    } | ConvertTo-Json | Set-Content -Path $Sauvegarde -Encoding UTF8
    Ok "anciens réglages sauvegardés ($Sauvegarde)"
}
$exceptions = @("localhost", "127.0.0.1", "<local>")
if ($HoteServeur -and $exceptions -notcontains $HoteServeur) { $exceptions = @($HoteServeur) + $exceptions }
Set-ValeurProxy "ProxyServer"   "127.0.0.1:8080" String
Set-ValeurProxy "ProxyOverride" ($exceptions -join ";") String
Set-ValeurProxy "AutoConfigURL" $null String   # un script PAC passerait avant le proxy
Set-ValeurProxy "ProxyEnable"   1 DWord
Update-ReglagesInternet
Ok "proxy réglé, sauf pour : $($exceptions -join ', ')"

Etape "5/5 Firefox : suivre le proxy et les certificats de Windows"
if (-not $Firefox) {
    Ok "Firefox n'est pas installé : rien à faire"
} else {
    New-Item -ItemType Directory -Force -Path (Split-Path $Politiques) | Out-Null
    $config = [pscustomobject]@{ policies = [pscustomobject]@{} }
    if (Test-Path $Politiques) {
        $existant = Get-Content $Politiques -Raw
        if ($existant -notmatch $Marque -and -not (Test-Path $PolAvant)) {
            Copy-Item $Politiques $PolAvant
            Ok "policies.json existant sauvegardé"
        }
        $config = $existant | ConvertFrom-Json
        if (-not $config.policies) { $config | Add-Member -Force policies ([pscustomobject]@{}) }
    }
    $config.policies | Add-Member -Force Proxy ([pscustomobject]@{ Mode = "system"; Locked = $false })
    $config.policies | Add-Member -Force Certificates ([pscustomobject]@{ ImportEnterpriseRoots = $true })
    $config | Add-Member -Force _installe_par "$Marque (scripts/installer-poste.ps1) : retirer avec -Desinstaller"
    Write-Utf8SansBom $Politiques ($config | ConvertTo-Json -Depth 10)
    Ok $Politiques
}

Write-Host "`nTerminé. Redémarrer les navigateurs, puis coller un IBAN dans ChatGPT (Chrome, Edge ou Firefox) :" -ForegroundColor Green
Write-Host "il est remplacé par [IBAN] et l'alerte apparaît sur le serveur." -ForegroundColor Green
Write-Host "Si Internet ne marche plus (agent arrêté) : relancer avec -Lancer, ou désinstaller avec -Desinstaller."
