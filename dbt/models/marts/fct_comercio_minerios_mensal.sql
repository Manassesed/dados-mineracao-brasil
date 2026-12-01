-- Comércio exterior de minério de ferro, cromita e manganês por mês, fluxo, produto e país,
-- com preço médio por tonelada e valor estimado em reais pelo câmbio médio do mês.
with cambio_mensal as (
    select date_trunc('month', data)::date as mes, avg(brl_por_usd) as brl_por_usd_medio
    from {{ ref('stg_cambio_usd') }}
    group by 1
),

comercio as (
    select fluxo, mes, produto, pais, sum(fob_usd) as fob_usd, sum(peso_kg) as peso_kg
    from {{ ref('stg_comex_minerios') }}
    group by fluxo, mes, produto, pais
)

select
    e.fluxo,
    e.mes,
    e.produto,
    e.pais,
    round(e.peso_kg / 1000.0, 1)                                          as toneladas,
    e.fob_usd,
    -- Envios abaixo de 1 t são amostras (poucos kg com valor alto): o preço por tonelada não faz sentido para eles.
    e.peso_kg < {{ var('amostra_kg') }}                                   as eh_amostra,
    -- Corte em dbt_project.yml (lote_pequeno_kg); o efeito de outros cortes fica em mart_sensibilidade_lote_pequeno.
    -- Lotes de 1 a 10 t são embarques especiais (ex.: cromita ensacada para o Equador a ~US$ 4.000/t):
    -- são vendas reais, mas distorcem a média do minério a granel, por isso ficam fora das análises de preço.
    e.peso_kg < {{ var('lote_pequeno_kg') }}                              as eh_lote_pequeno,
    case when e.peso_kg >= {{ var('amostra_kg') }} then round(e.fob_usd / (e.peso_kg / 1000.0), 2) end as preco_usd_por_t,
    round(c.brl_por_usd_medio, 4)                                         as brl_por_usd_medio,
    round(e.fob_usd * c.brl_por_usd_medio, 0)                             as fob_brl_estimado
from comercio e
left join cambio_mensal c on c.mes = e.mes
