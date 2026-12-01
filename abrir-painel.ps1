# Abre a página do agente de perguntas no navegador (http://localhost:8501). Ctrl+C encerra.
# Uso: .\abrir-painel.ps1     (na pasta AAMA-Dados)
Set-Location $PSScriptRoot
Start-Process "http://localhost:8501"
.\.venv\Scripts\streamlit.exe run agente\app.py --server.port 8501
