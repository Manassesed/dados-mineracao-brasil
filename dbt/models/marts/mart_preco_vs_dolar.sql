-- Pergunta de negócio: o preço dos nossos produtos acompanha o dólar?
-- Uma linha por mês, fluxo e produto, com preço médio ponderado (sem amostras), dólar médio e variações mês a mês.
with comercio as (
    select fluxo, produto, mes, sum(toneladas) as toneladas, sum(fob_usd) as fob_usd
    from {{ ref('fct_comercio_minerios_mensal') }}
    where not eh_lote_pequeno
    group by fluxo, produto, mes
),

cambio as (
    select date_trunc('month', data)::date as mes, avg(brl_por_usd) as brl_por_usd_medio
    from {{ ref('stg_cambio_usd') }}
    group by 1
),

mensal as (
    select
        e.fluxo,
        e.produto,
        e.mes,
        round(e.toneladas, 1)                                   as toneladas,
        round(e.fob_usd / e.toneladas, 2)                       as preco_usd_por_t,
        round(c.brl_por_usd_medio, 4)                           as brl_por_usd_medio,
        round(e.fob_usd / e.toneladas * c.brl_por_usd_medio, 2) as preco_brl_por_t
    from comercio e
    join cambio c on c.mes = e.mes
    where e.toneladas > 0
)

select
    *,
    round((preco_usd_por_t / lag(preco_usd_por_t) over (partition by fluxo, produto order by mes) - 1) * 100, 2)     as var_preco_usd_pct,
    round((brl_por_usd_medio / lag(brl_por_usd_medio) over (partition by fluxo, produto order by mes) - 1) * 100, 2) as var_dolar_pct
from mensal
order by fluxo, produto, mes
