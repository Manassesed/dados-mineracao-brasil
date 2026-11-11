{#- Usa o nome do schema definido no projeto (staging, marts) sem prefixo do target. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name is not none else target.schema }}
{%- endmacro %}
