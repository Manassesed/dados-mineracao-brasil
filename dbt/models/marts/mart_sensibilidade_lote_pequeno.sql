-- Pergunta de governança: o preço médio depende do corte escolhido para "lote pequeno"?
-- Recalcula o preço médio de exportação dos últimos 12 meses publicados com cada corte de
-- sensibilidade_cortes_t (dbt_project.yml) e compara com o corte em uso (lote_pequeno_kg).
-- Dois níveis, com o lote julgado no mesmo grão das tabelas que usam a regra:
--   produto: país + mês + produto (como fct_comercio_minerios_mensal);
--   tipo:    país + mês + NCM (como mart_preco_por_tipo; ex.: pelota contra finos).
-- Sugestão recebida em 11/2026: testar cortes vizinhos (5 t e 20 t), porque é aí que a regra pesa.
{% set cortes = var('sensibilidade_cortes_t') %}
{% set corte_atual_t = var('lote_pequeno_kg') / 1000 %}

with periodo as (
    select max(mes) as ate_mes, (max(mes) - interval 11 month)::date as de_mes
    from {{ ref('stg_comex_minerios') }}
    where fluxo = 'export'
),

exportacao as (
    select s.*
    from {{ ref('stg_comex_minerios') }} s, periodo p
    where s.fluxo = 'export' and s.mes between p.de_mes and p.ate_mes
),

lotes as (
    select 'produto' as nivel, produto, 'Todos' as tipo, pais, mes,
           sum(peso_kg) / 1000.0 as toneladas, sum(fob_usd) as fob_usd
    from exportacao
    group by produto, pais, mes
    union all
    select 'tipo' as nivel, produto, subproduto as tipo, pais, mes,
           sum(peso_kg) / 1000.0 as toneladas, sum(fob_usd) as fob_usd
    from exportacao
    group by produto, subproduto, pais, mes
),

cortes as (
    select unnest([{{ cortes | join(', ') }}]) as corte_t
),

por_corte as (
    select
        l.nivel, l.produto, l.tipo, c.corte_t,
        c.corte_t = {{ corte_atual_t }}                                              as eh_corte_atual,
        sum(l.toneladas)                                                            as toneladas_total,
        sum(l.toneladas) filter (where l.toneladas < c.corte_t)                     as toneladas_fora,
        count(*) filter (where l.toneladas < c.corte_t)                             as lotes_fora,
        sum(l.fob_usd) filter (where l.toneladas >= c.corte_t)
            / nullif(sum(l.toneladas) filter (where l.toneladas >= c.corte_t), 0)   as preco_usd_por_t
    from lotes l
    cross join cortes c
    group by l.nivel, l.produto, l.tipo, c.corte_t
)

select
    nivel,
    produto,
    tipo,
    corte_t,
    eh_corte_atual,
    lotes_fora,
    round(coalesce(toneladas_fora, 0), 1)                                           as toneladas_fora,
    round(100 * coalesce(toneladas_fora, 0) / toneladas_total, 2)                   as volume_fora_pct,
    round(preco_usd_por_t, 2)                                                       as preco_usd_por_t,
    round(100 * (preco_usd_por_t / max(preco_usd_por_t) filter (where eh_corte_atual)
        over (partition by nivel, produto, tipo) - 1), 2)                           as var_vs_corte_atual_pct,
    p.de_mes,
    p.ate_mes
from por_corte, periodo p
order by nivel, produto, tipo, corte_t
