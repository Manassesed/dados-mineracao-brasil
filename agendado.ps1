# Execução agendada (tarefa mensal do Windows "AAMA-Dados - atualizacao mensal").
# Roda o pipeline completo e guarda a saída em logs\, um arquivo por execução.
# Para desligar: Agendador de Tarefas do Windows > Biblioteca > "AAMA-Dados - atualizacao mensal" > Desabilitar.
$raiz = $PSScriptRoot
$logs = Join-Path $raiz 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs ("execucao-{0:yyyy-MM-dd_HHmm}.log" -f (Get-Date))
$falhou = $true
try {
    & (Join-Path $raiz 'executar.ps1') *>&1 | Out-File -FilePath $log -Encoding utf8
    $falhou = ($LASTEXITCODE -ne 0)
}
catch { "PROBLEMA: a execucao parou no meio: $_" | Out-File -FilePath $log -Append -Encoding utf8 }
"FIM {0:yyyy-MM-dd HH:mm}" -f (Get-Date) | Out-File -FilePath $log -Append -Encoding utf8

# Aviso de falha: um arquivo na Area de Trabalho, que some sozinho quando uma execucao terminar sem problemas.
$aviso = Join-Path ([Environment]::GetFolderPath('Desktop')) 'AAMA-Dados - FALHA na atualizacao.txt'
if ($falhou) {
    $linhas = @("A atualizacao mensal de {0:dd/MM/yyyy HH:mm} teve problemas:" -f (Get-Date))
    $linhas += Select-String -Path $log -Pattern '^PROBLEMA: ' | ForEach-Object { $_.Line }
    $linhas += "Log completo: $log"
    $linhas | Out-File -FilePath $aviso -Encoding utf8
    exit 1   # o Agendador de Tarefas mostra o codigo 1 em "Resultado da ultima execucao"
}
if (Test-Path $aviso) { Remove-Item $aviso }
exit 0
