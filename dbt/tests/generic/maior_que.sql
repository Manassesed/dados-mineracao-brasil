{#- Teste genérico: falha nas linhas em que a coluna não é maior que o limite. -#}
{% test maior_que(model, column_name, valor) %}
select *
from {{ model }}
where {{ column_name }} is not null and {{ column_name }} <= {{ valor }}
{% endtest %}

{#- Teste genérico de modelo: falha quando a combinação de colunas se repete. -#}
{% test combinacao_unica(model, colunas) %}
select {{ colunas | join(', ') }}, count(*) as repeticoes
from {{ model }}
group by {{ colunas | join(', ') }}
having count(*) > 1
{% endtest %}

{#- Teste genérico: falha nas linhas fora do intervalo [minimo, maximo]. -#}
{% test entre(model, column_name, minimo, maximo) %}
select *
from {{ model }}
where {{ column_name }} is not null and ({{ column_name }} < {{ minimo }} or {{ column_name }} > {{ maximo }})
{% endtest %}
