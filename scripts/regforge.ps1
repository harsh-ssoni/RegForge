<#
.SYNOPSIS
  Start/stop/inspect the RegForge stack on Podman.

.EXAMPLE
  .\scripts\regforge.ps1 up          # build + start everything
  .\scripts\regforge.ps1 up redis qdrant neo4j
  .\scripts\regforge.ps1 status      # containers + /health/ready
  .\scripts\regforge.ps1 logs backend worker
  .\scripts\regforge.ps1 down        # stop (data volumes are kept)

.NOTES
  Containers start with --health-on-failure=restart. Podman's Docker-compatible
  API does not expose health status to WatchDock, so an unhealthy container is
  restarted instead: that self-heals it AND produces stop/start events, which
  WatchDock turns into phone alerts (verified with Podman 5.8).
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('up', 'down', 'status', 'logs', 'restart', 'build')]
    [string]$Command = 'status',
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$Services = @()
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$podman = (Get-Command podman -ErrorAction SilentlyContinue).Source
if (-not $podman) { $podman = 'C:\Program Files\RedHat\Podman\podman.exe' }
if (-not (Test-Path $podman)) { throw 'Podman not found. Install it: winget install -e --id RedHat.Podman' }

function Invoke-Compose([string[]]$ComposeArgs, [switch]$SelfHeal) {
    # podman-compose is the compose provider; call it directly so the
    # --podman-run-args option is passed through reliably.
    $env:PATH = "$(Split-Path $podman);$env:PATH"
    if ($SelfHeal) {
        & python -m podman_compose --podman-run-args='--health-on-failure=restart' @ComposeArgs
    } else {
        & python -m podman_compose @ComposeArgs
    }
    if ($LASTEXITCODE -ne 0) { throw "podman-compose $($ComposeArgs -join ' ') failed ($LASTEXITCODE)" }
}

# Podman refuses --health-on-failure for containers without a health check,
# so those start without it. (watchdock's image has no shell to probe with;
# migrate and ollama-init are one-shot jobs.)
$noHealthCheck = @('migrate', 'ollama-init', 'watchdock')
$infra = @('redis', 'qdrant', 'neo4j', 'ollama')
$app = @('backend', 'worker', 'test-runner', 'web')

function Start-Stack([string[]]$Only) {
    $want = if ($Only.Count) { $Only } else { $infra + $noHealthCheck + $app }
    Invoke-Compose @('build')
    $healthy = @($want | Where-Object { $infra -contains $_ })
    if ($healthy.Count) { Invoke-Compose (@('up', '-d', '--no-deps') + $healthy) -SelfHeal }
    $plain = @($want | Where-Object { $noHealthCheck -contains $_ })
    if ($plain.Count) { Invoke-Compose (@('up', '-d', '--no-deps') + $plain) }
    if ($want -contains 'migrate') {
        & $podman wait regforge-migrate | Out-Null   # schema must be current first
    }
    $apps = @($want | Where-Object { $app -contains $_ })
    if ($apps.Count) { Invoke-Compose (@('up', '-d', '--no-deps') + $apps) -SelfHeal }
}

foreach ($f in '.env', 'backend\.env') {
    if (-not (Test-Path $f)) { throw "$f is missing. Copy it from $f.example (see docs\PODMAN.md)." }
}

$machine = & $podman machine inspect --format '{{.State}}' 2>$null
if ($machine -ne 'running') { & $podman machine start | Out-Null }

# GPU mode: Ollama runs natively on Windows. Containers reach Windows through
# the WSL VM's default gateway, whose address can change after a reboot, so
# it is detected on every run and passed to compose (overrides .env).
$dotenv = Get-Content '.env' -ErrorAction SilentlyContinue
if ($dotenv -match '^OLLAMA_ON_WINDOWS=true') {
    $port = (($dotenv -match '^OLLAMA_WINDOWS_PORT=') -replace '^OLLAMA_WINDOWS_PORT=', '') | Select-Object -First 1
    if (-not $port) { $port = '11435' }
    $gw = (& $podman machine ssh "ip route show default | awk '{print `$3}'" 2>$null | Select-Object -Last 1).Trim()
    if ($gw) {
        $env:OLLAMA_BASE_URL = "http://${gw}:${port}"
        Write-Host "Using Windows Ollama (GPU) at $env:OLLAMA_BASE_URL"
    }
    $infra = @($infra | Where-Object { $_ -ne 'ollama' })   # no CPU-only container
    $noHealthCheck = @($noHealthCheck | Where-Object { $_ -ne 'ollama-init' })
}

switch ($Command) {
    'build'   { Invoke-Compose (@('build') + $Services) }
    'up'      { Start-Stack $Services }
    'down'    { Invoke-Compose @('down') }
    'restart' { Invoke-Compose (@('restart') + $Services) }
    'logs'    { Invoke-Compose (@('logs', '-f', '--tail', '100') + $Services) }
    'status'  {
        & $podman ps -a --filter 'name=regforge' --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
        Write-Host ''
        try {
            $ready = Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 http://localhost:8001/health/ready
            $body = $ready.Content | ConvertFrom-Json
        } catch {
            $body = $null
            if ($_.Exception.Response) {
                $reader = New-Object IO.StreamReader($_.Exception.Response.GetResponseStream())
                $body = $reader.ReadToEnd() | ConvertFrom-Json
            }
        }
        if ($body) {
            Write-Host "API readiness: $($body.status)"
            $body.components | Format-Table name, status, latency_ms, detail -AutoSize
        } else {
            Write-Host 'API not reachable on http://localhost:8001'
        }
    }
}
