-- O FRED marca meses sem valor com "." ; esses meses ficam de fora.
select
    cast(data as date)                         as mes,
    cast(valor as decimal(10, 2))              as preco_usd_por_t_seca,
    _ingerido_em
from {{ source('raw', 'ferro_internacional') }}
where valor is not null and valor <> '.'
