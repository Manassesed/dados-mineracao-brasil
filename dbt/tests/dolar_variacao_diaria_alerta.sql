-- Alerta (não bloqueia): variação diária do dólar acima de 5%.
-- Pode ser um choque real de mercado, mas merece conferência antes de usar o dado num relatório.
-- O limite de erro (10%) fica em dolar_variacao_diaria.sql.
-- Datas já conferidas por uma pessoa (seed alertas_dolar_conferidos) não disparam de novo.
{{ config(severity='warn') }}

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
    round(abs(brl_por_usd / brl_por_usd_anterior - 1) * 100, 2) as variacao_pct
from cotacoes
where brl_por_usd_anterior is not null
  and abs(brl_por_usd / brl_por_usd_anterior - 1) > 0.05
  and data not in (select data from {{ ref('alertas_dolar_conferidos') }})
