-- O nome da unidade da Receita vem com o código na frente ("0717800 - PORTO DE ITAGUAI"): separo os dois
-- e deixo o nome em formato de título para ler no painel.
select
    make_date(cast(c.ano as integer), cast(c.mes as integer), 1)   as mes,
    c.ncm,
    p.produto,
    p.subproduto,
    c.uf,
    split_part(c.urf, ' - ', 1)                                     as urf_codigo,
    trim(regexp_replace(c.urf, '^[0-9]+ - ', ''))                    as urf_nome,
    cast(c.fob_usd as bigint)                                       as fob_usd,
    cast(c.peso_kg as bigint)                                       as peso_kg,
    c._ingerido_em
from {{ source('raw', 'comex_estado_porto') }} c
left join {{ ref('produtos_ncm') }} p on p.ncm = c.ncm
