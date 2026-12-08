<#
.SYNOPSIS
    Analyse manuelle et lisible du plugin de démonstration vulnérable : Gitleaks puis Semgrep.

.DESCRIPTION
    Lance, dans le terminal, Gitleaks puis Semgrep sur la version VULNÉRABLE du plugin de
    démonstration (demo/phase11/annuaire_demo.vulnerable.php.modele), avec les mêmes versions
    épinglées que la pipeline (.github/workflows/security.yml). Avant chaque outil, la commande
    exacte est affichée ; ensuite, chaque résultat : règle, fichier, ligne, sévérité.

    Rien n'est envoyé à DefectDojo, rien n'est écrit dans reports/ : aucune métrique, aucune
    alerte. L'analyse se fait dans un dossier temporaire supprimé à la fin.

    # DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION : le modèle contient une injection SQL
    # et une clé d'API codée en dur. La clé est FACTICE, tirée au hasard à chaque exécution,
    # et n'est jamais affichée (Gitleaks --redact ; le script n'affiche aucune ligne de code).

    Versions :
      - Semgrep : SEMGREP_IMAGE de security.yml (version + empreinte), mêmes --config que le job.
      - Gitleaks : la pipeline télécharge le binaire officiel GITLEAKS_VERSION (vérifié par
        SHA-256). Ici : l'image officielle de la même version, épinglée par empreinte. Le script
        refuse de tourner si GITLEAKS_VERSION change dans security.yml sans mise à jour ci-dessous.
      - Gitleaks analyse un dossier (« dir ») et non l'historique Git (« git ») : le plugin
        vulnérable n'est jamais commité sur main.

.PARAMETER Outil
    tous (défaut), gitleaks ou semgrep.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\scan_manuel.ps1
    powershell -ExecutionPolicy Bypass -File scripts\scan_manuel.ps1 -Outil semgrep
#>
param(
    [ValidateSet("tous", "gitleaks", "semgrep")]
    [string]$Outil = "tous"
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# Image Gitleaks : même version que la pipeline, épinglée par empreinte.
$GitleaksVersionEpinglee = "8.30.1"
$GitleaksEmpreinte = "sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"

$Racine = Split-Path -Parent $PSScriptRoot
$Modeles = Join-Path $Racine "demo\phase11"
$Regles = Join-Path $Racine "security\semgrep\regles"
$ConfGitleaks = Join-Path $Racine "security"

function Write-Titre([string]$Texte) {
    Write-Host ""
    Write-Host ("=" * 78) -ForegroundColor DarkCyan
    Write-Host "  $Texte" -ForegroundColor Cyan
    Write-Host ("=" * 78) -ForegroundColor DarkCyan
}

function Get-ValeurWorkflow([string]$Cle) {
    $yml = Get-Content (Join-Path $Racine ".github\workflows\security.yml") -Raw -Encoding UTF8
    $m = [regex]::Match($yml, "(?m)^\s*$Cle\s*:\s*`"([^`"]+)`"")
    if (-not $m.Success) { throw "$Cle introuvable dans .github/workflows/security.yml" }
    return $m.Groups[1].Value
}

function Format-Commande([string[]]$Arguments) {
    # Affichage fidèle : chaque argument contenant un espace est entre guillemets.
    $parties = foreach ($a in $Arguments) { if ($a -match '\s') { "`"$a`"" } else { $a } }
    return "docker " + ($parties -join " ")
}

function Invoke-Docker([string]$Nom, [string[]]$Arguments, [switch]$SansSortieOutil) {
    Write-Host "Commande exécutée :" -ForegroundColor Gray
    Write-Host ("  " + (Format-Commande $Arguments)) -ForegroundColor Yellow
    Write-Host ""
    $debut = Get-Date
    if ($SansSortieOutil) {
        # Le rapport texte de Semgrep recopie les lignes de code (dont, le cas échéant, celle
        # de la clé factice) : seul le tableau ci-dessous, sans code, est affiché.
        & docker @Arguments | Out-Null
    } else {
        & docker @Arguments
    }
    $code = $LASTEXITCODE
    $duree = [math]::Round(((Get-Date) - $debut).TotalSeconds)
    if ($code -ne 0) { throw "$Nom a échoué (code $code)" }
    Write-Host "$Nom terminé en $duree s" -ForegroundColor Gray
}

# Barème de la security gate (security/policy.yml) : CVSS « security-severity » de Semgrep,
# à défaut ERROR -> high, WARNING -> medium, INFO -> low ; un secret est toujours critical.
function Get-SeveriteSemgrep($Resultat) {
    $cvss = $Resultat.extra.metadata.'security-severity'
    if ($cvss) {
        $v = [double]::Parse([string]$cvss, [Globalization.CultureInfo]::InvariantCulture)
        $niveau = if ($v -ge 9) { "CRITICAL" } elseif ($v -ge 7) { "HIGH" } elseif ($v -ge 4) { "MEDIUM" } else { "LOW" }
        return "$niveau (CVSS $cvss)"
    }
    switch ($Resultat.extra.severity) {
        "ERROR" { return "HIGH (ERROR)" }
        "WARNING" { return "MEDIUM (WARNING)" }
        default { return "LOW ($($Resultat.extra.severity))" }
    }
}

function Write-Resultats([string]$Nom, $Lignes) {
    Write-Host ""
    if (-not $Lignes -or @($Lignes).Count -eq 0) {
        Write-Host "$Nom : aucun résultat" -ForegroundColor Green
        return
    }
    Write-Host "$Nom : $(@($Lignes).Count) résultat(s)" -ForegroundColor Red
    $Lignes | Format-Table -AutoSize -Wrap @(
        @{ Label = "Règle"; Expression = { $_.Regle } },
        @{ Label = "Fichier"; Expression = { $_.Fichier } },
        @{ Label = "Ligne"; Expression = { $_.Ligne }; Align = "Right" },
        @{ Label = "Sévérité"; Expression = { $_.Severite } }
    ) | Out-String -Width 200 | Write-Host
}

# --------------------------------------------------------------------------- vérifications
& docker version --format "{{.Server.Version}}" *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker ne répond pas : démarrer Docker Desktop." }

$gitleaksPipeline = Get-ValeurWorkflow "GITLEAKS_VERSION"
if ($gitleaksPipeline -ne $GitleaksVersionEpinglee) {
    throw "La pipeline utilise Gitleaks $gitleaksPipeline, ce script $GitleaksVersionEpinglee : mettre à jour `$GitleaksVersionEpinglee et `$GitleaksEmpreinte."
}
$ImageGitleaks = "zricethezav/gitleaks:v$GitleaksVersionEpinglee@$GitleaksEmpreinte"
$ImageSemgrep = Get-ValeurWorkflow "SEMGREP_IMAGE"

# --------------------------------------------------------------------------- sources
# Arbre minimal, comme dans la branche de démonstration : app/plugins/annuaire_demo/annuaire_demo.php
$travail = Join-Path ([IO.Path]::GetTempPath()) ("scan-manuel-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
$src = Join-Path $travail "src"
$sortie = Join-Path $travail "rapports"
$plugin = Join-Path $src "app\plugins\annuaire_demo"
New-Item -ItemType Directory -Force -Path $plugin, $sortie | Out-Null

try {
    $octets = New-Object byte[] 24
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($octets)
    $cleFactice = [Convert]::ToBase64String($octets).Replace("+", "-").Replace("/", "_").TrimEnd("=")
    $modele = Get-Content (Join-Path $Modeles "annuaire_demo.vulnerable.php.modele") -Raw -Encoding UTF8
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText((Join-Path $plugin "annuaire_demo.php"), $modele.Replace("{{CLE_FACTICE}}", $cleFactice), $utf8)

    Write-Titre "Analyse manuelle : plugin annuaire_demo, version VULNÉRABLE (démonstration)"
    Write-Host "Modèle   : demo/phase11/annuaire_demo.vulnerable.php.modele"
    Write-Host "Analysé  : app/plugins/annuaire_demo/annuaire_demo.php (copie temporaire, clé factice aléatoire)"
    Write-Host "Dossier  : $src"
    Write-Host "Envoi    : aucun (ni DefectDojo, ni Prometheus, ni alerte)"

    # ----------------------------------------------------------------------- Gitleaks
    if ($Outil -in "tous", "gitleaks") {
        Write-Titre "Gitleaks $GitleaksVersionEpinglee : secrets (configuration security/gitleaks.toml)"
        Invoke-Docker "Gitleaks" @(
            "run", "--rm",
            "-v", "${src}:/src:ro",
            "-v", "${ConfGitleaks}:/conf:ro",
            "-v", "${sortie}:/out",
            $ImageGitleaks,
            "dir", "/src", "--config", "/conf/gitleaks.toml", "--redact", "--no-banner",
            "--exit-code", "0", "--report-format", "json", "--report-path", "/out/gitleaks.json")
        $rapport = Get-Content (Join-Path $sortie "gitleaks.json") -Raw -Encoding UTF8 | ConvertFrom-Json
        $lignes = foreach ($r in @($rapport)) {
            if ($null -eq $r) { continue }
            [pscustomobject]@{
                Regle    = $r.RuleID
                Fichier  = ($r.File -replace '^/src/', '')
                Ligne    = $r.StartLine
                Severite = "CRITICAL (secret)"
            }
        }
        Write-Resultats "Gitleaks" $lignes
    }

    # ----------------------------------------------------------------------- Semgrep
    if ($Outil -in "tous", "semgrep") {
        Write-Titre "Semgrep $(($ImageSemgrep -split '@')[0] -replace '^.*:', '') : SAST (p/php, p/owasp-top-ten, p/secrets + règles du projet)"
        Invoke-Docker "Semgrep" @(
            "run", "--rm",
            "-v", "${src}:/src:ro",
            "-v", "${Regles}:/regles:ro",
            "-v", "${sortie}:/out",
            "-w", "/src",
            $ImageSemgrep,
            "semgrep", "scan", "--metrics", "off", "--quiet",
            "--config", "p/php", "--config", "p/owasp-top-ten", "--config", "p/secrets",
            "--config", "/regles",
            "--json-output", "/out/semgrep.json", ".") -SansSortieOutil
        $rapport = Get-Content (Join-Path $sortie "semgrep.json") -Raw -Encoding UTF8 | ConvertFrom-Json
        $lignes = foreach ($r in @($rapport.results)) {
            [pscustomobject]@{
                Regle    = ($r.check_id -replace '^regles\.', '')
                Fichier  = $r.path
                Ligne    = $r.start.line
                Severite = Get-SeveriteSemgrep $r
            }
        }
        Write-Resultats "Semgrep" $lignes
    }

    Write-Host ""
    Write-Host "Sévérités ramenées au barème de la security gate (security/policy.yml) : la pipeline bloquerait dès 1 CRITICAL." -ForegroundColor Gray
}
finally {
    # La copie contient la clé factice : rien ne reste sur le disque.
    Remove-Item -Recurse -Force -LiteralPath $travail -ErrorAction SilentlyContinue
}
