-- Regra de qualidade: o dólar não pode variar mais de 10% de um dia útil para o seguinte.
-- Uma variação maior quase sempre é erro na fonte (vírgula no lugar errado, dia faltando).
-- O teste passa quando esta consulta volta vazia; cada linha devolvida é um dia que quebra a regra.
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
  and abs(brl_por_usd / brl_por_usd_anterior - 1) > 0.10
