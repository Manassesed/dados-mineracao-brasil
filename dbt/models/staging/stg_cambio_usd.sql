select
    strptime(data, '%d/%m/%Y')::date      as data,
    cast(valor as decimal(10, 4))          as brl_por_usd,
    _ingerido_em
from {{ source('raw', 'cambio_usd') }}
