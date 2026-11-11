-- Exportação de manganês por mês e país, com preço médio e valor em reais pelo câmbio médio do mês.
with cambio_mensal as (
    select date_trunc('month', data)::date as mes, avg(brl_por_usd) as brl_por_usd_medio
    from {{ ref('stg_cambio_usd') }}
    group by 1
),

exportacao as (
    select mes, pais, sum(fob_usd) as fob_usd, sum(peso_kg) as peso_kg
    from {{ ref('stg_comex_manganes') }}
    group by mes, pais
)

select
    e.mes,
    e.pais,
    round(e.peso_kg / 1000.0, 1)                                         as toneladas,
    e.fob_usd,
    -- Envios abaixo de 1 t são amostras (poucos kg com valor alto): o preço por tonelada não faz sentido para eles.
    e.peso_kg < 1000                                                      as eh_amostra,
    case when e.peso_kg >= 1000 then round(e.fob_usd / (e.peso_kg / 1000.0), 2) end as preco_usd_por_t,
    round(c.brl_por_usd_medio, 4)                                         as brl_por_usd_medio,
    round(e.fob_usd * c.brl_por_usd_medio, 0)                             as fob_brl_estimado
from exportacao e
left join cambio_mensal c on c.mes = e.mes
