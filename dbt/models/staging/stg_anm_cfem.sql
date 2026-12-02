-- Arrecadação da CFEM com tipos corretos. Todas as substâncias ficam aqui, porque a completude do mês
-- (mart_cfem_mensal) é medida pelo total de linhas da fonte; o produto vem do de-para substancias_anm.
select
    make_date(cast(c.ano as integer), cast(c.mes as integer), 1)  as mes,
    c.substancia,
    s.produto,
    c.uf,
    c.codigo_municipio,
    c.municipio,
    {{ numero_br('c.valor_recolhido') }}                           as valor_recolhido_brl,
    -- Quantidade declarada: tem erros grosseiros de declaração; fica aqui só para consulta, fora dos marts.
    {{ numero_br('c.quantidade_comercializada') }}                 as quantidade_declarada,
    trim(c.unidade_medida)                                         as unidade_medida,
    c._arquivo_modificado_em,
    c._ingerido_em
from {{ source('raw', 'anm_cfem') }} c
left join {{ ref('substancias_anm') }} s on s.fonte = 'cfem' and s.substancia = c.substancia
