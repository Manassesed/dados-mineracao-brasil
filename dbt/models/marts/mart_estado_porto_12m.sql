-- Aprofundamento para a estratégia: de quais estados sai a exportação e por quais portos ou alfândegas,
-- nos 12 meses mais recentes publicados, por produto.
-- Lotes abaixo de 10 t por mês, NCM, estado e unidade ficam fora, pela mesma regra de eh_lote_pequeno.
with ultimos_meses as (
    select distinct mes from {{ ref('stg_comex_estado_porto') }}
    order by mes desc
    limit 12
),

base as (
    select s.*
    from {{ ref('stg_comex_estado_porto') }} s
    join ultimos_meses u on u.mes = s.mes
    where s.peso_kg >= 10000
),

agrupado as (
    select produto, uf, urf_codigo, urf_nome, sum(peso_kg) as peso_kg, sum(fob_usd) as fob_usd
    from base
    group by produto, uf, urf_codigo, urf_nome
)

select
    produto,
    uf,
    urf_codigo,
    urf_nome,
    round(peso_kg / 1000.0, 1)                                                   as toneladas,
    fob_usd,
    round(fob_usd / (peso_kg / 1000.0), 2)                                       as preco_usd_por_t,
    round(peso_kg * 100.0 / sum(peso_kg) over (partition by produto), 2)         as participacao_pct,
    (select min(mes) from ultimos_meses)                                         as de_mes,
    (select max(mes) from ultimos_meses)                                         as ate_mes
from agrupado
order by produto, peso_kg desc
