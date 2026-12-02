-- Governança da CFEM: a ANM já publicou o mês por inteiro?
-- Uma linha por mês do arquivo (todas as substâncias), inclusive meses em que ferro, cromita e manganês não
-- tiveram nenhum pagamento publicado (esses meses nem aparecem em mart_cfem_mensal).
-- Em 12/2026 o arquivo trazia cerca de 10 a 20 mil pagamentos por mês até jun/2026 e só algumas centenas de
-- jul a nov/2026. Regra: incompleto quando o total fica abaixo de cfem_completude_pct da mediana dos 12 meses anteriores.
with linhas_mes as (
    select mes, count(*) as linhas_fonte, round(sum(valor_recolhido_brl), 2) as valor_total_brl
    from {{ ref('stg_anm_cfem') }}
    group by mes
),

referencia as (
    select
        *,
        median(linhas_fonte) over (order by mes range between interval 12 month preceding
                                                     and interval 1 month preceding) as mediana_linhas_12m
    from linhas_mes
)

select
    mes,
    linhas_fonte,
    valor_total_brl,
    mediana_linhas_12m,
    round(linhas_fonte / mediana_linhas_12m * 100, 1)                                            as linhas_pct_da_mediana,
    coalesce(linhas_fonte < mediana_linhas_12m * {{ var('cfem_completude_pct') }} / 100.0, false) as mes_incompleto,
    mes = max(mes) over ()                                                                       as eh_ultimo_mes_do_arquivo
from referencia
order by mes
