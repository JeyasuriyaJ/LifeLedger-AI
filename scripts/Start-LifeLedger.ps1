[CmdletBinding(DefaultParameterSetName='Start')]
param(
    [Parameter(ParameterSetName='Check')][switch]$CheckOnly,
    [Parameter(ParameterSetName='Init',Mandatory=$true)][switch]$Initialize,
    [Parameter(ParameterSetName='Init')][switch]$WithOllama,
    [ValidateRange(5,600)][int]$TimeoutSeconds=120
)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    if ($Initialize) {
        if (Test-Path -LiteralPath .env) { throw 'Existing .env preserved. Omit -Initialize.' }
        $random=[Security.Cryptography.RandomNumberGenerator]::Create()
        try {
            $settings=foreach ($key in 'DATABASE_PASSWORD','S3_ACCESS_KEY','S3_SECRET_KEY','INTERNAL_TOKEN','JWT_SECRET') {
                $bytes=New-Object byte[] 32
                $random.GetBytes($bytes)
                "$key=$([Convert]::ToBase64String($bytes))"
            }
            if ($WithOllama) {
                $settings+=@('COMPOSE_PROFILES=ollama','AI_PROVIDER=ollama','AI_MODEL=qwen2.5:0.5b')
            }
            $settings | Out-File -FilePath .env -Encoding ascii -NoClobber
        } finally { $random.Dispose() }
        Write-Output 'Created local settings. Follow the first-install steps in README.md to build the containers.'
        return
    }
    if (!(Test-Path -LiteralPath .env)) { throw 'Missing .env. Restore your settings. Use -Initialize only on a fresh installation.' }
    if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Install Docker Desktop before starting LifeLedger.' }
    docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait for the engine to run.' }
    $configured=@(docker compose config --services)
    if ($LASTEXITCODE -ne 0) { throw 'Compose configuration failed. Check .env and compose.yaml.' }
    $required=@('db','storage','worker','api','web')
    if ($configured -contains 'ollama') { $required+='ollama' }
    $created=@(docker compose ps --all --services)
    if ($LASTEXITCODE -ne 0) { throw 'Could not read Compose service status.' }
    $missing=@($required | Where-Object { $created -notcontains $_ })
    if ($missing.Count) { throw "Missing containers: $($missing -join ', '). Follow README.md to create them." }
    if (!$CheckOnly) {
        # Start existing containers only. Never rebuild the API or recreate the database here.
        $active=@(docker compose ps --status running --services)
        if ($LASTEXITCODE -ne 0) { throw 'Could not read running services.' }
        $stopped=@($required | Where-Object { $active -notcontains $_ })
        if ($stopped.Count) {
            docker compose start @stopped
            if ($LASTEXITCODE -ne 0) { throw 'Compose could not start the existing containers.' }
        }
    }
    $deadline=(Get-Date).AddSeconds($TimeoutSeconds)
    $url='http://localhost:5173'
    $probe=@'
import json, os, urllib.request
for url in ('http://127.0.0.1:8001/health','http://storage:9000/minio/health/ready'):
    with urllib.request.urlopen(url,timeout=4):
        pass
mode=os.getenv('AI_PROVIDER')
if mode=='ollama':
    with urllib.request.urlopen(os.environ['OLLAMA_URL']+'/api/tags',timeout=5) as response:
        installed={model['name'] for model in json.load(response)['models']}
        needed=[os.environ['AI_MODEL'],os.getenv('EMBEDDING_MODEL')]
        if any(model and model not in installed for model in needed):
            raise SystemExit(1)
print('Assistant:',mode)
'@
    do {
        $running=@(docker compose ps --status running --services)
        $waiting=@($required | Where-Object { $running -notcontains $_ })
        if (!$waiting.Count) {
            try {
                $health=Invoke-RestMethod -Uri "$url/api/v1/health" -TimeoutSec 4
                $page=Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 4
                $waiting=@('web or API')
                if ($health.data.status -eq 'up' -and $page.Content -match 'id="root"') {
                    $waiting=@('database')
                    docker compose exec -T db pg_isready -U lifeledger -d lifeledger | Out-Null
                    if ($LASTEXITCODE -eq 0) {
                        $waiting=@('worker, storage or assistant model')
                        $probe | docker compose exec -T worker python - 2>$null
                        if ($LASTEXITCODE -eq 0) { break }
                    }
                }
            } catch { Write-Verbose $_.Exception.GetType().Name }
            if (!$waiting.Count) { $waiting=@('web or API') }
        }
        if ($CheckOnly -or (Get-Date) -ge $deadline) { throw "Not ready: $($waiting -join ', '). Run docker compose ps." }
        Start-Sleep -Seconds 2
    } while ($true)
    Write-Output "LifeLedger is ready. Open $url"
} finally {
    Pop-Location
}
