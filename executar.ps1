# Pipeline completo: ingestao das APIs publicas -> dbt (modelos + testes) -> frescor das fontes -> documentacao
# -> exportacao -> indice do RAG (so os trechos novos ou alterados geram embeddings).
# Uso: .\executar.ps1     (na pasta AAMA-Dados)
$ErrorActionPreference = 'Stop'
$env:DBT_SEND_ANONYMOUS_USAGE_STATS = 'false'
$raiz = $PSScriptRoot
Push-Location $raiz
try {
    Write-Host "== 1/6 Ingestao das APIs publicas =="
    .\.venv\Scripts\python.exe ingestao\ingerir.py
    if ($LASTEXITCODE -ne 0) { Write-Host "Alguma fonte falhou; veja raw._log_ingestao. Os dados anteriores dessa fonte foram mantidos." }

    Set-Location (Join-Path $raiz 'dbt')
    Write-Host "== 2/6 dbt build (tabela de produtos, modelos e testes de qualidade) =="
    ..\.venv\Scripts\dbt.exe build --profiles-dir .
    $buildOk = ($LASTEXITCODE -eq 0)   # avisos (warn) nao contam como falha; so erros
    Write-Host "== 3/6 Frescor das fontes =="
    ..\.venv\Scripts\dbt.exe source freshness --profiles-dir .
    Write-Host "== 4/6 Documentacao e linhagem =="
    ..\.venv\Scripts\dbt.exe docs generate --profiles-dir .

    Set-Location $raiz
    Write-Host "== 5/6 Exportacao para o Power BI (pasta exportar) =="
    if ($buildOk) {
        .\.venv\Scripts\python.exe ingestao\exportar.py
    }
    else {
        Write-Host "EXPORTACAO PULADA: o dbt build teve erro (modelo ou teste reprovado; veja a etapa 2). A pasta exportar continua com a versao anterior."
    }

    # O indice do RAG usa o Gemini (chave no .env). Se falhar (sem chave, sem internet, limite do plano gratis),
    # o pipeline nao para: o indice anterior continua valendo e da para rodar de novo depois.
    Write-Host "== 6/6 Indice do RAG (documentacao do projeto) =="
    try {
        $ErrorActionPreference = 'Continue'
        .\.venv\Scripts\python.exe agente\rag.py --indexar 2>&1 | ForEach-Object { "$_" }
        if ($LASTEXITCODE -ne 0) { Write-Host "Indice do RAG nao foi atualizado (veja a mensagem acima). Para tentar de novo: .\.venv\Scripts\python.exe agente\rag.py --indexar" }
    }
    catch { Write-Host "Indice do RAG nao foi atualizado: $_" }
    finally { $ErrorActionPreference = 'Stop' }
    Write-Host "Para ver a documentacao: cd dbt; ..\.venv\Scripts\dbt.exe docs serve --profiles-dir . --port 8081"
}
finally {
    Pop-Location
}
