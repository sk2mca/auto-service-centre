Set-Location $PSScriptRoot
docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Start Docker Desktop first, then run this again."; exit 1 }
if (-not (Test-Path .env)) {
  docker volume inspect auto-service-centre_pgdata *> $null
  if ($LASTEXITCODE -eq 0) { Write-Host "Old data exists but .env is missing. Copy your old .env here."; exit 1 }
  function rand($n) { $b = New-Object byte[] $n; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | ForEach-Object { '{0:x2}' -f $_ }) }
  $login = rand 6
  (Get-Content .env.example) -replace '^DJANGO_SECRET_KEY=.*', "DJANGO_SECRET_KEY=$(rand 32)" -replace '^POSTGRES_PASSWORD=.*', "POSTGRES_PASSWORD=$(rand 16)" -replace '^DJANGO_SUPERUSER_PASSWORD=.*', "DJANGO_SUPERUSER_PASSWORD=$login" | Set-Content -Encoding ascii .env
  Write-Host "Your login -> username: admin  password: $login  (also saved in .env)"
}
docker compose up -d --build
if ($LASTEXITCODE -eq 0) { Write-Host "Open http://localhost:8000" }
