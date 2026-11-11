-- Pergunta de negócio: o preço do manganês exportado pelo Brasil acompanha o dólar?
-- Uma linha por mês com o preço médio ponderado (sem amostras), o dólar médio e as variações mês a mês.
with exportacao as (
    select
        mes,
        sum(toneladas)   as toneladas,
        sum(fob_usd)     as fob_usd
    from {{ ref('fct_exportacao_manganes_mensal') }}
    where not eh_amostra
    group by mes
),

cambio as (
    select date_trunc('month', data)::date as mes, avg(brl_por_usd) as brl_por_usd_medio
    from {{ ref('stg_cambio_usd') }}
    group by 1
),

mensal as (
    select
        e.mes,
        round(e.toneladas, 1)                                   as toneladas,
        round(e.fob_usd / e.toneladas, 2)                       as preco_usd_por_t,
        round(c.brl_por_usd_medio, 4)                           as brl_por_usd_medio,
        round(e.fob_usd / e.toneladas * c.brl_por_usd_medio, 2) as preco_brl_por_t
    from exportacao e
    join cambio c on c.mes = e.mes
    where e.toneladas > 0
)

select
    *,
    round((preco_usd_por_t / lag(preco_usd_por_t) over (order by mes) - 1) * 100, 2)     as var_preco_usd_pct,
    round((brl_por_usd_medio / lag(brl_por_usd_medio) over (order by mes) - 1) * 100, 2) as var_dolar_pct
from mensal
order by mes
