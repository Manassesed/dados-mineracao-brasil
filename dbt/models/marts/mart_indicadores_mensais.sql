-- Um painel por mês: exportação de minério de ferro e de manganês, comércio de cromita (exportação e importação), dólar e chuva.
with comercio as (
    select
        mes,
        sum(toneladas) filter (where fluxo = 'export' and produto = 'Minério de ferro')  as ferro_export_t,
        sum(fob_usd)   filter (where fluxo = 'export' and produto = 'Minério de ferro')  as ferro_export_fob_usd,
        sum(toneladas) filter (where fluxo = 'export' and produto = 'Cromita')           as cromita_export_t,
        sum(toneladas) filter (where fluxo = 'import' and produto = 'Cromita')           as cromita_import_t,
        sum(fob_usd)   filter (where fluxo = 'import' and produto = 'Cromita')           as cromita_import_fob_usd,
        sum(toneladas) filter (where fluxo = 'export' and produto = 'Manganês')          as manganes_export_t,
        sum(fob_usd)   filter (where fluxo = 'export' and produto = 'Manganês')          as manganes_export_fob_usd
    from {{ ref('fct_comercio_minerios_mensal') }}
    where not eh_lote_pequeno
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
           count(*) filter (where chuva_mm >= 10) as dias_chuva_forte
    from {{ ref('stg_chuva_diaria') }}
    group by 1
),

-- Marcação de volume baixo, calculada em mart_preco_vs_dolar (regra em dbt_project.yml).
volume_baixo as (
    select
        mes,
        bool_or(eh_volume_baixo) filter (where fluxo = 'export' and produto = 'Minério de ferro') as ferro_volume_baixo,
        bool_or(eh_volume_baixo) filter (where fluxo = 'export' and produto = 'Cromita')          as cromita_export_volume_baixo,
        bool_or(eh_volume_baixo) filter (where fluxo = 'import' and produto = 'Cromita')          as cromita_import_volume_baixo,
        bool_or(eh_volume_baixo) filter (where fluxo = 'export' and produto = 'Manganês')         as manganes_volume_baixo
    from {{ ref('mart_preco_vs_dolar') }}
    group by mes
),

meses as (
    select mes from comercio
    union select mes from cambio
    union select mes from chuva
)

select
    m.mes,
    round(co.ferro_export_t, 1)                                         as ferro_export_t,
    round(co.ferro_export_fob_usd / nullif(co.ferro_export_t, 0), 2)    as ferro_preco_usd_por_t,
    round(co.cromita_export_t, 1)                                       as cromita_export_t,
    round(co.cromita_import_t, 1)                                       as cromita_import_t,
    round(co.cromita_import_fob_usd / nullif(co.cromita_import_t, 0), 2) as cromita_import_preco_usd_por_t,
    round(co.manganes_export_t, 1)                                      as manganes_export_t,
    round(co.manganes_export_fob_usd / nullif(co.manganes_export_t, 0), 2) as manganes_preco_usd_por_t,
    round(c.brl_por_usd_medio, 4)                                       as brl_por_usd_medio,
    round(c.variacao_cambio_no_mes, 4)                                  as variacao_cambio_no_mes,
    ch.chuva_mm,
    ch.dias_chuva_forte,
    co.mes is not null                                                  as comercio_publicado,
    vb.ferro_volume_baixo,
    vb.cromita_export_volume_baixo,
    vb.cromita_import_volume_baixo,
    vb.manganes_volume_baixo
from meses m
left join comercio co on co.mes = m.mes
left join volume_baixo vb on vb.mes = m.mes
left join cambio c on c.mes = m.mes
left join chuva ch on ch.mes = m.mes
order by m.mes
