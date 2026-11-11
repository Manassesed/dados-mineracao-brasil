-- Completude (alerta): todo mês entre o primeiro e o último publicado deve ter exportação de manganês.
-- Um mês sem nenhuma linha é suspeito: pode ser falha na consulta à API, e não ausência real de exportação.
{{ config(severity='warn') }}

with meses_com_dado as (
    select distinct mes from {{ ref('stg_comex_manganes') }}
),

calendario as (
    select unnest(generate_series(min(mes), max(mes), interval 1 month))::date as mes
    from meses_com_dado
)

select c.mes as mes_sem_dado
from calendario c
left join meses_com_dado d on d.mes = c.mes
where d.mes is null
