-- Dias em que o dólar variou mais de 5% contra o dia útil anterior (a mesma regra do teste de alerta).
-- Vira tabela para que o painel possa avisar a diretoria, do mais recente para o mais antigo.
with cotacoes as (
    select
        data,
        brl_por_usd,
        lag(data)        over (order by data) as data_anterior,
        lag(brl_por_usd) over (order by data) as brl_por_usd_anterior
    from {{ ref('stg_cambio_usd') }}
)

select
    data,
    data_anterior,
    brl_por_usd_anterior,
    brl_por_usd,
    round((brl_por_usd / brl_por_usd_anterior - 1) * 100, 2) as variacao_pct
from cotacoes
where brl_por_usd_anterior is not null
  and abs(brl_por_usd / brl_por_usd_anterior - 1) > 0.05
order by data desc
