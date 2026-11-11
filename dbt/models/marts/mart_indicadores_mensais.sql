-- Um painel por mês: exportação total de manganês do Brasil, preço médio, dólar médio e chuva no local da mina.
with exportacao as (
    select mes, sum(toneladas) as toneladas, sum(fob_usd) as fob_usd, count(distinct pais) as paises_destino
    from {{ ref('fct_exportacao_manganes_mensal') }}
    group by mes
),

cambio as (
    select date_trunc('month', data)::date as mes,
           avg(brl_por_usd) as brl_por_usd_medio,
           max(brl_por_usd) - min(brl_por_usd) as variacao_cambio_no_mes
    from {{ ref('stg_cambio_usd') }}
    group by 1
),

chuva as (
    select date_trunc('month', data)::date as mes,
           sum(chuva_mm) as chuva_mm,
           count(*) filter (where chuva_mm >= 10) as dias_chuva_forte,
           count(*) as dias_com_dado
    from {{ ref('stg_chuva_diaria') }}
    group by 1
),

meses as (
    select mes from exportacao
    union select mes from cambio
    union select mes from chuva
)

select
    m.mes,
    round(e.toneladas, 1)                                          as exportacao_brasil_t,
    e.fob_usd                                                      as exportacao_brasil_fob_usd,
    round(e.fob_usd / nullif(e.toneladas, 0), 2)                   as preco_medio_usd_por_t,
    e.paises_destino,
    round(c.brl_por_usd_medio, 4)                                  as brl_por_usd_medio,
    round(c.variacao_cambio_no_mes, 4)                             as variacao_cambio_no_mes,
    ch.chuva_mm,
    ch.dias_chuva_forte,
    ch.dias_com_dado                                               as dias_com_dado_de_chuva,
    e.mes is not null                                              as exportacao_publicada
from meses m
left join exportacao e on e.mes = m.mes
left join cambio c on c.mes = m.mes
left join chuva ch on ch.mes = m.mes
order by m.mes
