-- Completude (alerta): a exportação de minério de ferro precisa ter dado em todo mês entre o primeiro e o último publicado.
-- O Brasil exporta minério de ferro todo mês; um mês sem linha indica falha na consulta à API (foi assim que os dezembros sumiram).
-- A cromita fica de fora: o Brasil exporta pouca cromita, e meses sem embarque são normais.
{{ config(severity='warn') }}

with meses_com_dado as (
    select distinct mes from {{ ref('stg_comex_minerios') }}
    where fluxo = 'export' and produto = 'Minério de ferro'
),

calendario as (
    select unnest(generate_series(min(mes), max(mes), interval 1 month))::date as mes
    from meses_com_dado
)

select c.mes as mes_sem_dado
from calendario c
left join meses_com_dado d on d.mes = c.mes
where d.mes is null
