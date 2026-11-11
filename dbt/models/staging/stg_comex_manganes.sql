select
    make_date(cast(ano as integer), cast(mes as integer), 1)  as mes,
    ncm,
    ncm_descricao,
    pais,
    cast(fob_usd as bigint)                                    as fob_usd,
    cast(peso_kg as bigint)                                    as peso_kg,
    _ingerido_em
from {{ source('raw', 'comex_manganes') }}
