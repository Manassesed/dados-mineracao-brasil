{#- Converte número em texto no formato da ANM (vírgula decimal, sem separador de milhar; às vezes notação
    científica, ex.: '4,3E-4') para double. Texto vazio vira nulo. -#}
{% macro numero_br(coluna) -%}
try_cast(nullif(replace(trim({{ coluna }}), ',', '.'), '') as double)
{%- endmacro %}
