-- Completude da CFEM (alerta): lista os meses incompletos de mart_cfem_completude, exceto o último mês do
-- arquivo (esse está sempre em andamento). Em 12/2026 o alerta mostrou jul a out/2026: a ANM quase não
-- publicou pagamentos desses meses. Baixar o arquivo de novo e conferir se o buraco foi preenchido.
{{ config(severity='warn') }}

select mes, linhas_fonte, linhas_pct_da_mediana
from {{ ref('mart_cfem_completude') }}
where mes_incompleto and not eh_ultimo_mes_do_arquivo
