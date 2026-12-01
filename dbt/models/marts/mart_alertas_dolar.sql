-- Dias em que o dólar variou mais de 5% contra o dia útil anterior (a mesma regra do teste de alerta).
-- Vira tabela para que o painel possa avisar a diretoria, do mais recente para o mais antigo.
-- A conclusão da conferência (seed alertas_dolar_conferidos) vem ao lado; sem ela, o alerta está pendente.
with cotacoes as (
    select
        data,
        brl_por_usd,
        lag(data)        over (order by data) as data_anterior,
        lag(brl_por_usd) over (order by data) as brl_por_usd_anterior
    from {{ ref('stg_cambio_usd') }}
)

select
    c.data,
    c.data_anterior,
    c.brl_por_usd_anterior,
    c.brl_por_usd,
    round((c.brl_por_usd / c.brl_por_usd_anterior - 1) * 100, 2) as variacao_pct,
    coalesce(v.conclusao, 'pendente de conferência')               as conclusao,
    v.motivo,
    v.conferido_em,
    v.fonte                                                        as fonte_conferencia
from cotacoes c
left join {{ ref('alertas_dolar_conferidos') }} v on v.data = c.data
where c.brl_por_usd_anterior is not null
  and abs(c.brl_por_usd / c.brl_por_usd_anterior - 1) > 0.05
order by c.data desc
