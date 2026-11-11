# Pipeline completo: ingestao das APIs publicas -> dbt (modelos + testes) -> frescor das fontes -> documentacao.
# Uso: .\executar.ps1     (na pasta AAMA-Dados)
$ErrorActionPreference = 'Stop'
$env:DBT_SEND_ANONYMOUS_USAGE_STATS = 'false'
$raiz = $PSScriptRoot
Push-Location $raiz
try {
    Write-Host "== 1/4 Ingestao das APIs publicas =="
    .\.venv\Scripts\python.exe ingestao\ingerir.py
    if ($LASTEXITCODE -ne 0) { Write-Host "Alguma fonte falhou; veja raw._log_ingestao. Os dados anteriores dessa fonte foram mantidos." }

    Set-Location (Join-Path $raiz 'dbt')
    Write-Host "== 2/4 dbt build (modelos + testes de qualidade) =="
    ..\.venv\Scripts\dbt.exe build --profiles-dir .
    Write-Host "== 3/4 Frescor das fontes =="
    ..\.venv\Scripts\dbt.exe source freshness --profiles-dir .
    Write-Host "== 4/4 Documentacao e linhagem =="
    ..\.venv\Scripts\dbt.exe docs generate --profiles-dir .
    Write-Host "Para ver a documentacao: cd dbt; ..\.venv\Scripts\dbt.exe docs serve --profiles-dir . --port 8081"
}
finally {
    Pop-Location
}
