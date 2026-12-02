-- Pergunta de negócio: em que estados a mineração de ferro, cromita e manganês paga royalty (CFEM), por mês?
-- Uma linha por mês, produto e estado. O total do Brasil fica em mart_cfem_mensal.
-- Usa o valor recolhido em reais. A quantidade declarada fica de fora: tem erros grosseiros de declaração.
-- A marcação mes_incompleto vem de mart_cfem_completude (lá aparecem também os meses sem nenhum pagamento
-- destes produtos). Não some meses incompletos com os outros.
with por_produto as (
    select mes, produto, uf,
           sum(valor_recolhido_brl)          as valor_recolhido_brl,
           count(distinct codigo_municipio)  as municipios,
           count(*)                          as pagamentos
    from {{ ref('stg_anm_cfem') }}
    where produto is not null
    group by mes, produto, uf
)

select
    p.mes,
    p.produto,
    p.uf,
    round(p.valor_recolhido_brl, 2)                                            as valor_recolhido_brl,
    round(p.valor_recolhido_brl / sum(p.valor_recolhido_brl) over (partition by p.mes, p.produto) * 100, 2)
                                                                               as participacao_uf_pct,
    p.municipios,
    p.pagamentos,
    c.mes_incompleto
from por_produto p
join {{ ref('mart_cfem_completude') }} c on c.mes = p.mes
order by p.produto, p.mes, p.uf
