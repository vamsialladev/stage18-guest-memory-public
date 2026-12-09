<#
.SYNOPSIS
  Store the stage-only Anthropic key and the live settings in this repository's .env, without showing the key.

.DESCRIPTION
  Asks for the key with hidden input (nothing is echoed or printed), checks its shape, then writes or updates these
  lines in .env, keeping every other line as it was:

    ANTHROPIC_API_KEY   the stage18-only key
    S18_PROVIDER_MODE   live   (the name this stage's app and eval read)
    S18_SPEND_CAP_USD   the cap, at most 10 (the name this stage's app and eval read)
    AIP_PROVIDER_MODE   live   (the copied Stage 12 gateway's name for the same setting, kept equal)
    AIP_SPEND_CAP_USD   the cap

  The file is written as UTF-8 without a BOM, with LF line endings. Refuses unless .env is git-ignored. Never prints
  the key, its length or any part of it.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\set_env_secret.ps1 -Cap 2.00
#>
[CmdletBinding()]
param(
    [string]$Cap = "2.00",
    [string]$EnvPath = "",
    # Tests only. Interactive use leaves this out and gets the hidden prompt.
    [System.Security.SecureString]$Key
)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not $EnvPath) { $EnvPath = Join-Path (Split-Path -Parent $PSScriptRoot) ".env" }
$EnvPath = [System.IO.Path]::GetFullPath($EnvPath)
$dir = Split-Path -Parent $EnvPath

# 1. The cap: a number above 0 and at most the stage cap of $10.
$invariant = [System.Globalization.CultureInfo]::InvariantCulture
$capValue = 0.0
$parsed = [double]::TryParse($Cap, [System.Globalization.NumberStyles]::Float, $invariant, [ref]$capValue)
if (-not $parsed -or $capValue -le 0 -or $capValue -gt 10) {
    throw "Cap must be a number above 0 and at most 10 (got '$Cap'). Nothing written."
}
$capText = $capValue.ToString("0.00", $invariant)

# 2. .env must be git-ignored before a key goes anywhere near it.
$previous = $ErrorActionPreference
$ErrorActionPreference = "Continue"  # Windows PowerShell 5.1 turns native stderr into errors under Stop
try {
    & git -C $dir check-ignore -q -- $EnvPath 2>$null
    $ignored = ($LASTEXITCODE -eq 0)
} finally {
    $ErrorActionPreference = $previous
}
if (-not $ignored) { throw "$EnvPath is not git-ignored; refusing to write a key there. Nothing written." }

# 3. The key, from a hidden prompt.
if (-not $Key) { $Key = Read-Host -AsSecureString "Paste the stage18-only Anthropic key (input hidden)" }
$plain = [System.Net.NetworkCredential]::new("", $Key).Password
if (-not $plain -or -not $plain.StartsWith("sk-ant-") -or $plain -match "\s") {
    $plain = $null
    throw "That doesn't look like an Anthropic key (it should start with sk-ant- and have no spaces). Nothing written."
}

# 4. Update the lines in place; add the missing ones; keep everything else.
$settings = [ordered]@{
    ANTHROPIC_API_KEY = $plain
    S18_PROVIDER_MODE = "live"
    S18_SPEND_CAP_USD = $capText
    AIP_PROVIDER_MODE = "live"
    AIP_SPEND_CAP_USD = $capText
}
$lines = New-Object System.Collections.Generic.List[string]
if (Test-Path -LiteralPath $EnvPath) {
    foreach ($line in [System.IO.File]::ReadAllLines($EnvPath)) { $lines.Add($line) }  # drops a BOM if there was one
}
$found = @{}
for ($i = 0; $i -lt $lines.Count; $i++) {
    foreach ($name in $settings.Keys) {
        if ($lines[$i] -match "^\s*(export\s+)?$name\s*=") {
            $lines[$i] = "$name=$($settings[$name])"
            $found[$name] = $true
        }
    }
}
foreach ($name in $settings.Keys) {
    if (-not $found.ContainsKey($name)) { $lines.Add("$name=$($settings[$name])") }
}
$text = ($lines -join "`n") + "`n"
[System.IO.File]::WriteAllText($EnvPath, $text, (New-Object System.Text.UTF8Encoding $false))
$plain = $null
$settings = $null
$text = $null

Write-Host "Wrote $EnvPath (UTF-8 without BOM, git-ignored)."
Write-Host "  ANTHROPIC_API_KEY: set (value hidden)"
Write-Host "  S18_PROVIDER_MODE and AIP_PROVIDER_MODE: live"
Write-Host "  S18_SPEND_CAP_USD and AIP_SPEND_CAP_USD: $capText"
Write-Host "Every other line in .env was kept as it was."
