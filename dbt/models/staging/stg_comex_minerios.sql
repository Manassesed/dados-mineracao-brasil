select
    c.fluxo,
    make_date(cast(c.ano as integer), cast(c.mes as integer), 1)  as mes,
    c.ncm,
    p.produto,
    p.subproduto,
    c.pais,
    cast(c.fob_usd as bigint)                                      as fob_usd,
    cast(c.peso_kg as bigint)                                      as peso_kg,
    c._ingerido_em
from {{ source('raw', 'comex_minerios') }} c
left join {{ ref('produtos_ncm') }} p on p.ncm = c.ncm
