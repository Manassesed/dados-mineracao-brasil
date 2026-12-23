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
),

-- Referência de volume: mediana dos 12 meses anteriores (sem o próprio mês) do mesmo fluxo e produto.
-- Mediana, e não média, para que outro mês fora da curva não puxe a referência.
referencia as (
    select
        *,
        median(toneladas) over janela_12m as mediana_12m_t,
        count(*) over janela_12m          as meses_referencia
    from mensal
    window janela_12m as (partition by fluxo, produto order by mes
                          range between interval 12 month preceding and interval 1 month preceding)
)

select
    fluxo, produto, mes, toneladas, preco_usd_por_t, brl_por_usd_medio, preco_brl_por_t,
    round((preco_usd_por_t / lag(preco_usd_por_t) over (partition by fluxo, produto order by mes) - 1) * 100, 2)     as var_preco_usd_pct,
    round((brl_por_usd_medio / lag(brl_por_usd_medio) over (partition by fluxo, produto order by mes) - 1) * 100, 2) as var_dolar_pct,
    round(mediana_12m_t, 1)                                                          as mediana_12m_t,
    case when meses_referencia >= {{ var('volume_baixo_meses_minimos') }}
         then round(toneladas / mediana_12m_t * 100, 1) end                          as volume_pct_da_mediana,
    -- Corte em dbt_project.yml (volume_baixo_pct_mediana). Sem histórico suficiente, fica false.
    coalesce(meses_referencia >= {{ var('volume_baixo_meses_minimos') }}
             and toneladas < mediana_12m_t * {{ var('volume_baixo_pct_mediana') }} / 100.0, false) as eh_volume_baixo,
    -- Corte absoluto em dbt_project.yml (granel_minimo_t), só para exportação. Na maioria dos meses a cromita sai em
    -- até 600 t, em geral a US$ 450 a 800/t, e de vez em quando num navio a granel a cerca de US$ 180/t. A mediana não vê isso,
    -- porque o normal dela já é o lote pequeno. O preço de um tipo de mês não se compara com o do outro.
    fluxo = 'export' and toneladas < {{ var('granel_minimo_t') }}                    as eh_sem_granel
from referencia
order by fluxo, produto, mes
