# AAMA-Dados — laboratório de engenharia de dados e governança

Projeto de estudo, **sem custo e local**. Consome APIs públicas relevantes para o negócio de minério de manganês, guarda num banco local (DuckDB) e aplica governança com o dbt (testes de qualidade, documentação, linhagem, frescor). É separado do app AAMA.

## Segurança

- Só **lê** APIs públicas (Banco Central, Comex Stat, Open-Meteo). Nenhuma chave, senha ou dado da empresa.
- Tudo fica nesta pasta: Python isolado em `.venv`, banco em `dados\aama_dados.duckdb`. Apagar a pasta desfaz tudo.

## Fontes

| Tabela bruta | Fonte | O que é |
|---|---|---|
| `raw.cambio_usd` | Banco Central, SGS série 1 | Dólar comercial (venda), diário |
| `raw.comex_manganes` | Comex Stat / MDIC, NCM 26020010 e 26020090 | Exportação brasileira de manganês por mês e país |
| `raw.chuva_diaria` | Open-Meteo, arquivo histórico | Chuva diária no ponto de `config\fontes.json` |
| `raw._log_ingestao` | ingestão | Cada execução: linhas, status, erro |

Período: desde 01/01/2023 (`config\fontes.json`). **Troque as coordenadas da chuva pelas da mina**; o padrão é Marabá-PA, só como exemplo.

## Camadas

```
APIs públicas -> raw (texto como veio + origem + data) -> staging (tipos e nomes) -> marts (prontas para Power BI)
```

- `marts.fct_exportacao_manganes_mensal`: mês x país, toneladas, FOB em dólar, preço por tonelada, valor estimado em reais.
- `marts.mart_indicadores_mensais`: uma linha por mês com exportação total, preço médio, dólar médio, variação do dólar e chuva.

## Governança aplicada

- **Testes de qualidade** (33): chaves únicas, campos obrigatórios, faixas de valor (dólar entre 1 e 20, chuva entre 0 e 500 mm, preço por tonelada entre 1 e 2000 dólares).
- **Frescor**: aviso se uma fonte não for atualizada em 7 dias, erro após 30.
- **Documentação e linhagem**: cada tabela e coluna descrita, com dono, classificação, licença e URL da fonte (`dbt docs`).
- **Rastreabilidade**: cada linha bruta guarda fonte, URL consultada e data da ingestão.
- **Idempotência**: rodar de novo substitui os dados, não duplica.

Exemplo real: o teste de preço por tonelada **reprovou 6 linhas** na primeira execução. Eram amostras de poucos kg com valor alto. A regra virou a coluna `eh_amostra`, e o preço por tonelada fica vazio para elas.

## Como rodar

```
cd C:\Users\Cadu\Desktop\Projects\AAMA-Dados
.\executar.ps1
```

Documentação com linhagem no navegador:
```
cd dbt
..\.venv\Scripts\dbt.exe docs serve --profiles-dir . --port 8081
```

Power BI Desktop: conectar ao arquivo `dados\aama_dados.duckdb` exige um driver ODBC do DuckDB. Alternativa sem instalar nada: exportar os marts para CSV (próximo passo).

## Próximos passos de estudo

1. Exportar os marts para CSV/Parquet e montar o painel no Power BI Desktop.
2. Adicionar a ANM (produção mineral e CFEM) e a ANTAQ (portos).
3. Agente de perguntas sobre estes dados (RAG), com modelo local ou nível gratuito.
4. Repetir o mesmo fluxo no Microsoft Fabric (teste de 60 dias) para comparar.
