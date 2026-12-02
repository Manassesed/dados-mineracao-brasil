-- Pergunta de negócio: quanto o Brasil produz de minério de ferro, cromita e manganês, e onde?
-- Anuário Mineral Brasileiro (ANM), por ano e estado. Dado declaratório (Relatório Anual de Lavra), anual.
-- Bruta = minério como sai da mina (ROM); beneficiada = depois da usina, com o metal contido (teor).
select
    ano,
    produto,
    uf,
    round(producao_rom_t, 0)                                                   as producao_rom_t,
    round(producao_beneficiada_t, 0)                                           as producao_beneficiada_t,
    round(contido_t, 0)                                                        as contido_t,
    elemento_contido,
    round(contido_t / nullif(producao_beneficiada_t, 0) * 100, 2)              as teor_contido_pct,
    round(venda_beneficiada_t, 0)                                              as venda_beneficiada_t,
    round(valor_venda_beneficiada_brl, 0)                                      as valor_venda_beneficiada_brl,
    round(valor_venda_beneficiada_brl / nullif(venda_beneficiada_t, 0), 2)     as preco_medio_venda_brl_t,
    round(producao_beneficiada_t
          / nullif(sum(producao_beneficiada_t) over (partition by ano, produto), 0) * 100, 2)
                                                                               as participacao_uf_pct
from {{ ref('stg_anm_producao') }}
order by produto, ano, uf
