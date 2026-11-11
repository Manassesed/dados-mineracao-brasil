# Execução agendada (tarefa mensal do Windows "AAMA-Dados - atualizacao mensal").
# Roda o pipeline completo e guarda a saída em logs\, um arquivo por execução.
# Para desligar: Agendador de Tarefas do Windows > Biblioteca > "AAMA-Dados - atualizacao mensal" > Desabilitar.
$raiz = $PSScriptRoot
$logs = Join-Path $raiz 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs ("execucao-{0:yyyy-MM-dd_HHmm}.log" -f (Get-Date))
& (Join-Path $raiz 'executar.ps1') *>&1 | Out-File -FilePath $log -Encoding utf8
"FIM {0:yyyy-MM-dd HH:mm}" -f (Get-Date) | Out-File -FilePath $log -Append -Encoding utf8
