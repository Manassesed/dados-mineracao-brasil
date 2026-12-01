-- Pergunta de negócio: quanto o mercado paga a mais por um tipo de produto (ex.: pelota contra finos)?
-- Exportação por mês, produto e tipo (NCM), com o preço médio por tonelada.
-- Lotes abaixo do corte (lote_pequeno_kg, hoje 10 t) por país, mês e NCM ficam fora, pela mesma regra de eh_lote_pequeno.
with por_pais as (
    select mes, produto, subproduto, ncm, pais, sum(peso_kg) as peso_kg, sum(fob_usd) as fob_usd
    from {{ ref('stg_comex_minerios') }}
    where fluxo = 'export'
    group by mes, produto, subproduto, ncm, pais
)

select
    mes,
    produto,
    subproduto,
    ncm,
    round(sum(peso_kg) / 1000.0, 1)                          as toneladas,
    sum(fob_usd)                                             as fob_usd,
    round(sum(fob_usd) / (sum(peso_kg) / 1000.0), 2)         as preco_usd_por_t
from por_pais
where peso_kg >= {{ var('lote_pequeno_kg') }}
group by mes, produto, subproduto, ncm
order by produto, ncm, mes
