# CityPulse secrets generator for Windows (P0-01, R8) - same files as gen-keys.sh.
# Usage (PowerShell 7+):  pwsh -File infra/scripts/gen-keys.ps1 [-Force]
# Windows PowerShell 5.1 works too if openssl is on PATH (e.g. Git for Windows).
#
# Idempotent: existing files are kept unless -Force. fcm-service-account.json is NEVER
# overwritten. Values are never printed. Files are UTF-8 without BOM, no trailing newline
# (PEM files end with a single LF), exactly like the bash version.
[CmdletBinding()]
param([switch]$Force)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Dir = Join-Path $Root 'infra\secrets'
New-Item -ItemType Directory -Force -Path $Dir | Out-Null

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$Rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$script:Created = 0
$script:Kept = 0
$UseDotNetPem = $PSVersionTable.PSVersion.Major -ge 7
$OpenSsl = Get-Command openssl -ErrorAction SilentlyContinue
if (-not $UseDotNetPem -and -not $OpenSsl) {
    throw 'Needs PowerShell 7+ (.NET PEM export) or openssl on PATH.'
}

function Test-Want([string]$Name) {
    $p = Join-Path $Dir $Name
    if ((Test-Path $p) -and ((Get-Item $p).Length -gt 0) -and -not $Force) {
        Write-Host "  kept     $Name"
        $script:Kept++
        return $false
    }
    return $true
}

function Write-Secret([string]$Name, [string]$Value) {
    $p = Join-Path $Dir $Name
    [System.IO.File]::WriteAllText("$p.tmp", $Value, $Utf8NoBom)
    Move-Item -Force "$p.tmp" $p
    Write-Host "  created  $Name"
    $script:Created++
}

function Get-RandomBytes([int]$Count) {
    $b = New-Object byte[] $Count
    $Rng.GetBytes($b)
    return , $b
}

function Get-RandomHex([int]$Bytes) {
    return (-join ((Get-RandomBytes $Bytes) | ForEach-Object { $_.ToString('x2') }))
}

function ConvertTo-Lf([string]$Text) {
    $t = $Text -replace "`r`n", "`n"
    if (-not $t.EndsWith("`n")) { $t += "`n" }
    return $t
}

function New-JwtPair {
    $priv = Join-Path $Dir 'jwt_private.pem'
    $pub = Join-Path $Dir 'jwt_public.pem'
    if ($UseDotNetPem) {
        $rsa = [System.Security.Cryptography.RSA]::Create(3072)
        try {
            [System.IO.File]::WriteAllText("$priv.tmp", (ConvertTo-Lf $rsa.ExportPkcs8PrivateKeyPem()), $Utf8NoBom)
            [System.IO.File]::WriteAllText("$pub.tmp", (ConvertTo-Lf $rsa.ExportSubjectPublicKeyInfoPem()), $Utf8NoBom)
        } finally { $rsa.Dispose() }
    } else {
        & $OpenSsl.Source genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$priv.tmp" 2>$null
        & $OpenSsl.Source pkey -in "$priv.tmp" -pubout -out "$pub.tmp" 2>$null
    }
    Move-Item -Force "$priv.tmp" $priv
    Move-Item -Force "$pub.tmp" $pub
    Write-Host '  created  jwt_private.pem + jwt_public.pem'
    $script:Created += 2
}

function New-JwtPublicFromPrivate {
    $priv = Join-Path $Dir 'jwt_private.pem'
    $pub = Join-Path $Dir 'jwt_public.pem'
    if ($UseDotNetPem) {
        $rsa = [System.Security.Cryptography.RSA]::Create()
        try {
            $rsa.ImportFromPem([System.IO.File]::ReadAllText($priv))
            [System.IO.File]::WriteAllText("$pub.tmp", (ConvertTo-Lf $rsa.ExportSubjectPublicKeyInfoPem()), $Utf8NoBom)
        } finally { $rsa.Dispose() }
    } else {
        & $OpenSsl.Source pkey -in $priv -pubout -out "$pub.tmp" 2>$null
    }
    Move-Item -Force "$pub.tmp" $pub
    Write-Host '  created  jwt_public.pem (derived from the kept private key)'
    $script:Created++
}

Write-Host 'secrets dir: infra/secrets'

# JWT RS256 key pair (RSA 3072, PKCS#8 private / SPKI public)
$pubPath = Join-Path $Dir 'jwt_public.pem'
if (Test-Want 'jwt_private.pem') {
    New-JwtPair
} elseif (-not ((Test-Path $pubPath) -and ((Get-Item $pubPath).Length -gt 0))) {
    New-JwtPublicFromPrivate
} else {
    Write-Host '  kept     jwt_public.pem'
    $script:Kept++
}

# AES-256-GCM and HMAC keys: 32 random bytes, base64
foreach ($f in 'aes_key', 'hmac_key') {
    if (Test-Want $f) { Write-Secret $f ([Convert]::ToBase64String((Get-RandomBytes 32))) }
}

# Passwords: 48 hex chars (192 bits)
foreach ($f in 'postgres_admin_password', 'identity_svc_password', 'civic_svc_password',
    'emergency_svc_password', 'emergency_archive_password', 'redis_password', 'minio_root_password') {
    if (Test-Want $f) { Write-Secret $f (Get-RandomHex 24) }
}

if (Test-Want 'minio_root_user') { Write-Secret 'minio_root_user' ("citypulse-" + (Get-RandomHex 4)) }

# FCM service account: placeholder only if missing; never overwritten
$fcm = Join-Path $Dir 'fcm-service-account.json'
if (Test-Path $fcm) {
    Write-Host '  kept     fcm-service-account.json (never overwritten)'
    $script:Kept++
} else {
    [System.IO.File]::WriteAllText($fcm, '{}', $Utf8NoBom)
    Write-Host '  created  fcm-service-account.json (placeholder {} - push stays disabled until the real key is copied in)'
    $script:Created++
}

$Rng.Dispose()
Write-Host "done: $($script:Created) created, $($script:Kept) kept"
