select
    cast(data as date)                     as data,
    cast(chuva_mm as decimal(8, 1))        as chuva_mm,
    local,
    cast(latitude as double)               as latitude,
    cast(longitude as double)              as longitude,
    _ingerido_em
from {{ source('raw', 'chuva_diaria') }}
