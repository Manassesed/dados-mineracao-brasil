-- Pergunta de negócio: quanto de royalty (CFEM) a mineração de ferro, cromita e manganês pagou por mês no Brasil?
-- Total nacional por mês e produto. A divisão por estado fica em mart_cfem_estado_mensal.
-- Usa o valor recolhido em reais. A quantidade declarada fica de fora: tem erros grosseiros de declaração.
-- Todo mês do arquivo aparece para todo produto, mesmo sem pagamento publicado (valor 0): assim um mês que a
-- ANM ainda não publicou não some da série. Meses com mes_incompleto = true não estão completos.
with por_produto as (
    select mes, produto,
           sum(valor_recolhido_brl)          as valor_recolhido_brl,
           count(distinct uf)                as estados,
           count(distinct codigo_municipio)  as municipios,
           count(*)                          as pagamentos
    from {{ ref('stg_anm_cfem') }}
    where produto is not null
    group by mes, produto
),

produtos as (
    select distinct produto from {{ ref('substancias_anm') }}
)

select
    c.mes,
    pr.produto,
    round(coalesce(p.valor_recolhido_brl, 0), 2)  as valor_recolhido_brl,
    coalesce(p.estados, 0)                        as estados,
    coalesce(p.municipios, 0)                     as municipios,
    coalesce(p.pagamentos, 0)                     as pagamentos,
    c.mes_incompleto
from {{ ref('mart_cfem_completude') }} c
cross join produtos pr
left join por_produto p on p.mes = c.mes and p.produto = pr.produto
order by pr.produto, c.mes
