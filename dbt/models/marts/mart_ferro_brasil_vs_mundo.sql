-- Pergunta de negócio: o Brasil vende minério de ferro com desconto em relação ao preço internacional?
-- Compara, mês a mês, o preço internacional (FMI: CFR China, 62% Fe, tonelada seca) com o FOB brasileiro dos finos e granulado.
-- A diferença não é só desconto: inclui o frete até a China, a umidade (o Comex Stat pesa tonelada úmida) e o teor de cada embarque.
with brasil as (
    select mes, toneladas, preco_usd_por_t as fob_brasil_usd_t
    from {{ ref('mart_preco_por_tipo') }}
    where ncm = '26011100'
)

select
    i.mes,
    i.preco_usd_por_t_seca                                                as preco_internacional_usd_t,
    b.fob_brasil_usd_t,
    round(i.preco_usd_por_t_seca - b.fob_brasil_usd_t, 2)                 as diferenca_usd_t,
    round(b.fob_brasil_usd_t / i.preco_usd_por_t_seca * 100, 1)           as brasil_em_pct_do_internacional
from {{ ref('stg_ferro_internacional') }} i
join brasil b on b.mes = i.mes
order by i.mes
