# Pipeline completo: ingestao das APIs publicas -> dbt (modelos + testes) -> frescor das fontes -> documentacao
# -> exportacao -> indice do RAG (so os trechos novos ou alterados geram embeddings).
# Uso: .\executar.ps1     (na pasta AAMA-Dados)
$ErrorActionPreference = 'Stop'
$env:DBT_SEND_ANONYMOUS_USAGE_STATS = 'false'
$raiz = $PSScriptRoot
$problemas = @()   # o que deu errado; vira o resumo no fim e o codigo de saida
Push-Location $raiz
try {
    Write-Host "== 1/6 Ingestao das APIs publicas =="
    .\.venv\Scripts\python.exe ingestao\ingerir.py
    if ($LASTEXITCODE -ne 0) { Write-Host "Alguma fonte falhou; veja raw._log_ingestao. Os dados anteriores dessa fonte foram mantidos."; $problemas += "Ingestao: uma ou mais fontes falharam (linhas ERRO da etapa 1)." }

    Set-Location (Join-Path $raiz 'dbt')
    Write-Host "== 2/6 dbt build (tabela de produtos, modelos e testes de qualidade) =="
    ..\.venv\Scripts\dbt.exe build --profiles-dir .
    $buildOk = ($LASTEXITCODE -eq 0)   # avisos (warn) nao contam como falha; so erros
    if (-not $buildOk) { $problemas += "dbt build: modelo ou teste reprovado (etapa 2). A exportacao foi pulada." }
    Write-Host "== 3/6 Frescor das fontes =="
    ..\.venv\Scripts\dbt.exe source freshness --profiles-dir .
    if ($LASTEXITCODE -ne 0) { $problemas += "Frescor: fonte desatualizada alem do limite (etapa 3)." }
    Write-Host "== 4/6 Documentacao e linhagem =="
    ..\.venv\Scripts\dbt.exe docs generate --profiles-dir .
    if ($LASTEXITCODE -ne 0) { $problemas += "Documentacao: dbt docs generate falhou (etapa 4)." }

    Set-Location $raiz
    Write-Host "== 5/6 Exportacao para o Power BI (pasta exportar) =="
    if ($buildOk) {
        .\.venv\Scripts\python.exe ingestao\exportar.py
        if ($LASTEXITCODE -ne 0) { $problemas += "Exportacao: falhou no meio; a pasta exportar pode ter arquivos novos e antigos (etapa 5)." }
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
        if ($LASTEXITCODE -ne 0) { Write-Host "Indice do RAG nao foi atualizado (veja a mensagem acima). Para tentar de novo: .\.venv\Scripts\python.exe agente\rag.py --indexar"; $problemas += "Indice do RAG: nao foi atualizado (etapa 6)." }
    }
    catch { Write-Host "Indice do RAG nao foi atualizado: $_"; $problemas += "Indice do RAG: nao foi atualizado (etapa 6)." }
    finally { $ErrorActionPreference = 'Stop' }
    Write-Host "Para ver a documentacao: cd dbt; ..\.venv\Scripts\dbt.exe docs serve --profiles-dir . --port 8081"
}
finally {
    Pop-Location
}

Write-Host "== Resumo =="
if ($problemas.Count -eq 0) {
    Write-Host "Tudo certo: nenhuma etapa falhou."
    exit 0
}
$problemas | ForEach-Object { Write-Host "PROBLEMA: $_" }
exit 1
