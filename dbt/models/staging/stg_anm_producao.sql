-- Anuário Mineral Brasileiro (ANM): produção bruta e beneficiada por ano, estado e produto do projeto.
-- A fonte repete ano + estado + substância em algumas linhas (declarações separadas): aqui elas são somadas.
-- Unidades: para ferro, cromo e manganês a fonte usa toneladas (conferido em 12/2026).
with bruta as (
    select
        cast(b.ano as integer) as ano, b.uf, s.produto,
        sum({{ numero_br('b.producao_rom_t') }})   as producao_rom_t,
        sum({{ numero_br('b.venda_t') }})          as venda_bruta_t,
        sum({{ numero_br('b.valor_venda_brl') }})  as valor_venda_bruta_brl
    from {{ source('raw', 'anm_producao_bruta') }} b
    join {{ ref('substancias_anm') }} s on s.fonte = 'amb' and s.substancia = b.substancia
    group by all
),

beneficiada as (
    select
        cast(b.ano as integer) as ano, b.uf, s.produto,
        sum({{ numero_br('b.producao') }})            as producao_beneficiada_t,
        sum({{ numero_br('b.quantidade_contido') }})  as contido_t,
        any_value(nullif(trim(b.indicacao_contido), '')) as elemento_contido,
        sum({{ numero_br('b.venda') }})               as venda_beneficiada_t,
        sum({{ numero_br('b.valor_venda_brl') }})     as valor_venda_beneficiada_brl
    from {{ source('raw', 'anm_producao_beneficiada') }} b
    join {{ ref('substancias_anm') }} s on s.fonte = 'amb' and s.substancia = b.substancia
    group by all
)

select
    coalesce(br.ano, be.ano)         as ano,
    coalesce(br.uf, be.uf)           as uf,
    coalesce(br.produto, be.produto) as produto,
    br.producao_rom_t,
    br.venda_bruta_t,
    br.valor_venda_bruta_brl,
    be.producao_beneficiada_t,
    be.contido_t,
    be.elemento_contido,
    be.venda_beneficiada_t,
    be.valor_venda_beneficiada_brl
from bruta br
full join beneficiada be on be.ano = br.ano and be.uf = br.uf and be.produto = br.produto
