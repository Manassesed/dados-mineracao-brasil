# Dados públicos de mineração: do dado bruto à decisão

Pipeline de dados **de custo zero** que transforma dados públicos de comércio exterior em respostas diretas para quem decide numa mineradora exportadora de **minério de ferro, cromita e manganês**.

![Fluxo do projeto](docs/fluxo.png)

## O problema

Quem exporta minério precisa responder perguntas simples, todo mês:

1. Quanto o mercado está pagando pelo nosso produto agora?
2. O preço está subindo ou caindo?
3. O Brasil vende com desconto em relação ao preço internacional?
4. Para quem o Brasil vende, e quanto depende de um país só?
5. Quanto a qualidade vale a mais (pelota contra finos, por exemplo)?

Os dados para isso são públicos, mas estão espalhados, em formatos diferentes, com lacunas e com valores que distorcem médias. Este projeto organiza tudo, testa a qualidade e entrega tabelas prontas para painel.

## Fontes (todas públicas, sem chave)

| Fonte | O que traz |
|---|---|
| Comex Stat (MDIC) | Exportação brasileira por produto (NCM), país, estado e porto, mês a mês |
| Banco Central (SGS, série 1) | Dólar comercial diário |
| FMI, via FRED (PIORECRUSDM) | Preço internacional do minério de ferro, CFR China 62% Fe |
| NASA POWER | Chuva diária estimada num ponto configurável (média de uma área de dezenas de km) |
| ANM: arrecadação da CFEM | Royalty da mineração pago por mês, substância, estado e município |
| ANM: Anuário Mineral Brasileiro | Produção bruta e beneficiada por ano, substância e estado, com teor e vendas |

**ANM: arquivo baixado à mão.** O site de dados abertos da ANM tem um firewall que bloqueia programas (resposta 403), e o projeto não tenta contornar o bloqueio. Os três arquivos são baixados pelo navegador (links em `config/fontes.json`, catálogo no dados.gov.br) e salvos em `dados/manual/anm/`. A ingestão lê a pasta; se faltar um arquivo, avisa e mantém os dados anteriores. O frescor dessas fontes mede a data do arquivo: aviso depois de 45 dias. A coluna CPF/CNPJ da CFEM não entra no banco, porque em pessoa física é dado pessoal.

**Licenças: antes de vender.** Leitura dos termos feita em 23/12/2026; não substitui orientação jurídica.
- **Chuva (NASA POWER):** CC BY 4.0, permite uso comercial. Citação: "Dados obtidos do projeto POWER, do NASA Langley Research Center, financiado pela NASA Earth Science Division".
- **Preço internacional do ferro (FMI):** pode ser usado e redistribuído com a citação "Source: International Monetary Fund, Primary Commodity Prices", mas o FMI [pede que o uso comercial seja autorizado](https://www.imf.org/en/About/copyright-and-terms) por copyright@imf.org. **Sem essa autorização, não inclua `mart_ferro_brasil_vs_mundo` em produto pago.** A planilha do Banco Mundial não resolve: ela indica Bloomberg e Thomson Reuters como origem do minério de ferro.
- **Comex Stat, Banco Central e ANM:** termos ainda não conferidos para uso comercial.

## Arquitetura

```
APIs públicas + arquivos da ANM (baixados à mão)
   -> raw      (texto exatamente como veio + fonte, URL e data da ingestão)
   -> staging  (tipos, nomes e tabela mestre de produtos)
   -> marts    (tabelas de negócio, prontas para Power BI ou painel)
   -> exportar (Parquet e CSV)
```

- **Python** faz a ingestão, com nova tentativa automática quando a API limita requisições, tem erro no servidor ou a conexão cai.
- **DuckDB** é o banco analítico local, em um único arquivo.
- **dbt** faz as transformações, os testes, a documentação e a linhagem.
- **Agendador do Windows** roda tudo sozinho uma vez por mês e grava um log por execução.

## Governança

- **Mais de 130 verificações de qualidade** a cada execução: chaves únicas, campos obrigatórios, faixas de valor, relacionamento com a tabela mestre de produtos e testes de regra de negócio.
- **Exportação só com testes aprovados**: se o `dbt build` tiver erro, o `executar.ps1` pula a exportação e a pasta `exportar` continua com a versão anterior. Avisos não bloqueiam.
- **Verificação automática no GitHub**: a cada envio, o código é conferido (Python, JSON, scripts PowerShell e estrutura do dbt), sem dados reais. Os testes de qualidade dos dados rodam no `executar.ps1`.
- **Aviso de falha na execução mensal**: se alguma etapa falhar, o `agendado.ps1` cria na Área de Trabalho o arquivo `AAMA-Dados - FALHA na atualizacao.txt`, com o que falhou e o caminho do log. O arquivo some quando uma execução terminar sem problemas.
- **Alerta de dado desatualizado**: aviso se uma fonte passa 7 dias sem atualizar, erro após 30.
- **Alertas conferidos por uma pessoa**: um salto do dólar acima de 5% gera aviso até alguém registrar em `alertas_dolar_conferidos.csv` se foi choque real ou erro da fonte, com o motivo e onde conferiu. Exemplo: 26/10/2026, +9,19%, choque real (reação ao 2º turno da eleição), conferido na PTAX do Banco Central.
- **Documentação e linhagem** de cada tabela e coluna (`dbt docs`).
- **Rastreabilidade**: cada linha bruta guarda de onde veio e quando.
- **Regras de negócio versionadas no Git**, com o motivo de cada uma. Os cortes de amostra (1 t) e lote pequeno (10 t) ficam em `dbt_project.yml` (`vars`), num lugar só.
- **Análise de sensibilidade das regras**: `mart_sensibilidade_lote_pequeno` recalcula todo mês o preço médio com cortes de 1, 5, 10 e 20 t. Se a diferença para o corte em uso passar de 5%, um teste avisa. Com dados até novembro de 2026, a diferença máxima foi de 0,49% (cromita): a regra tira os lotes que distorcem o preço por país sem mudar as médias.
- **Meses com volume baixo marcados**: `eh_volume_baixo` em `mart_preco_vs_dolar` (e `*_volume_baixo` em `mart_indicadores_mensais`) marca o mês em que a tonelagem ficou abaixo de 25% da mediana dos 12 meses anteriores do mesmo produto e fluxo. Nesses meses o preço médio vem de poucos embarques. Exemplo: o manganês em abril de 2026 saiu a US$ 146,54/t, mas com 6 mil t, cerca de 6% do normal. O agente avisa quando cita um desses meses.
- **Meses sem embarque a granel marcados**: `eh_sem_granel` em `mart_preco_vs_dolar` marca o mês em que a exportação do produto ficou abaixo de 1.000 t. Vale para a cromita: na maioria dos meses saem até 600 t, em geral a US$ 450 a 800/t; em 4 dos 45 meses com dado saiu um volume a granel, acima de 8 mil t, a cerca de US$ 180/t. A regra da mediana não pega isso, porque o normal da cromita já é o lote pequeno. Exemplo: a queda de 63% entre outubro e novembro de 2026 é troca de tipo de venda, não de mercado.

## O que os testes encontraram

Os testes não ficaram só de enfeite. Estas regras do projeto nasceram de testes que reprovaram ou de conferências nos dados:

- **Meses faltando.** A API respondia "sucesso", mas os dezembros não vinham: ela aplica o intervalo de meses a cada ano. O teste de completude pegou, e a ingestão passou a consultar ano a ano.
- **Amostras distorcendo o preço.** Envios de poucos quilos com valor alto puxavam a média para cima. Virou a regra `eh_amostra` (abaixo de 1 t).
- **Lotes pequenos de cromita a ~US$ 4.000/t.** Eram vendas reais, mas não representam o minério a granel. Virou a regra `eh_lote_pequeno` (abaixo de 10 t), que fica fora das médias.
- **CFEM com meses pela metade.** Em 12/2026, o arquivo da ANM trazia de 10 a 20 mil pagamentos por mês até junho e só algumas centenas de julho a novembro. Virou a tabela `mart_cfem_completude` e a marcação `mes_incompleto`: um mês abaixo de 50% da mediana de 12 meses fica fora de totais, e um teste avisa enquanto o buraco existir. O agente diz que o mês ainda não foi publicado em vez de dizer que não houve pagamento.
- **Quantidade declarada na CFEM com erros grosseiros.** Em alguns meses, o ferro somava trilhões de toneladas (erro de declaração). Os marts usam só o valor pago em reais, que é estável.

## Exemplos de resposta (dados até novembro de 2026)

- Em novembro de 2026, os finos e o granulado de minério de ferro brasileiros saíram, em média, a **53,2% do preço internacional**; um ano antes eram 68,6%. Parte da diferença é frete e umidade, não só desconto.
- Nos 12 meses até novembro, a **China** comprou cerca de 71% do ferro, 70% do manganês e 96% da cromita exportados pelo Brasil.
- Nos 12 meses até novembro, a **pelota** foi vendida por cerca de **76% a mais** por tonelada que os finos; só em novembro, 109% a mais.
- **96,4%** da cromita exportada nos 12 meses até novembro saiu do Amapá: 95,3% pelo porto de Santana e 1,1% por Belém.

Os números mudam a cada atualização mensal.

## Tabelas entregues

| Tabela | Pergunta que responde |
|---|---|
| `fct_comercio_minerios_mensal` | Base: mês, produto, país, toneladas, valor e preço por tonelada |
| `mart_preco_vs_dolar` | O preço acompanha o dólar? O volume do mês foi normal? |
| `mart_preco_por_tipo` | Quanto vale a qualidade? |
| `mart_ferro_brasil_vs_mundo` | O Brasil vende com desconto lá fora? |
| `mart_estado_porto_12m` | Quem exporta e por qual porto? |
| `mart_indicadores_mensais` | Visão mensal de mercado, câmbio e clima |
| `mart_alertas_dolar` | O dólar teve algum salto fora do normal? |
| `mart_sensibilidade_lote_pequeno` | O preço muda se a regra de lote pequeno mudar? |
| `mart_producao_anual` | Quanto o Brasil produz de cada minério, e em que estado? (ANM, anual) |
| `mart_cfem_mensal` | Quanto a mineração pagou de royalty no mês? (ANM) |
| `mart_cfem_estado_mensal` | Em que estados a CFEM é paga? (ANM) |
| `mart_cfem_completude` | Até quando a CFEM está completa? (ANM) |

## Como rodar

Requisitos: Windows, Python 3.12 ou mais recente.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\executar.ps1
```

Documentação com linhagem no navegador:

```powershell
cd dbt
..\.venv\Scripts\dbt.exe docs serve --profiles-dir . --port 8081
```

## Agente de perguntas (em construção)

Pergunte em português e receba a resposta, a tabela que a sustenta e o SQL usado. A IA é o Gemini (plano grátis) e só consulta as tabelas `marts`, já testadas pelo dbt.

```powershell
# uma vez: crie o arquivo .env (fica fora do Git) com a chave de https://aistudio.google.com/apikey
"GEMINI_API_KEY=sua_chave" | Out-File -Encoding utf8 .env

.\.venv\Scripts\python.exe agente\perguntar.py "Quanto o Brasil exportou de cromita em 2026 e para quem?"
.\.venv\Scripts\python.exe agente\perguntar.py      # modo conversa
```

**Página web** (só no próprio PC): pergunta, texto, gráfico automático (linha para séries mensais e barras para rankings), tabela com download em CSV, o SQL usado e a data dos dados de cada fonte.

```powershell
.\abrir-painel.ps1          # abre http://localhost:8501
```

Como funciona:

1. O catálogo (tabelas, colunas, descrições do dbt e valores possíveis) vai junto com a pergunta para o Gemini, que devolve um SQL.
2. O SQL roda no DuckDB **só para leitura e sem acesso a arquivos**. Só um `SELECT` é aceito, com limite de 30 s e 200 linhas. Se der erro, o erro volta para o modelo corrigir (até 2 vezes).
3. O Gemini escreve a resposta usando só os números do resultado. As perguntas ficam registradas em `logs/perguntas.jsonl`.

**Avaliação:** `agente/perguntas_teste.json` traz 14 perguntas: 13 com uma consulta SQL de referência escrita à mão e 1 fora do escopo, que o agente deve recusar. O valor esperado sai do banco na hora, então o teste continua válido depois de cada atualização. Resultado em 01/12/2026, com as 9 perguntas da época: **9/9**, em duas rodadas. As perguntas acrescentadas depois (volume baixo, cromita sem granel e ANM) ainda não têm resultado registrado aqui.

```powershell
.\.venv\Scripts\python.exe agente\avaliar.py
```

A avaliação já pegou um erro real: o modelo chamava uma CTE de `pivot`, que é palavra reservada do DuckDB, e não conseguia corrigir sozinho com a mensagem de erro. Virou regra nas instruções.

## RAG: perguntas sobre a documentação

O agente de dados responde **números** (a IA escreve SQL e o banco calcula). O RAG responde **conhecimento em texto**: por que uma regra existe, como algo foi decidido, o que um alerta significa. Ele busca os trechos de documentação mais parecidos com a pergunta e a IA responde só com eles, citando a fonte de cada afirmação.

```powershell
.\.venv\Scripts\python.exe agente\rag.py --indexar      # lê os documentos e gera os embeddings
.\.venv\Scripts\python.exe agente\rag.py "Por que lotes abaixo de 10 t ficam fora da média?"
.\.venv\Scripts\python.exe agente\avaliar_rag.py        # avaliação
```

O `executar.ps1` atualiza o índice no fim de cada execução, inclusive a mensal agendada. Só os trechos novos ou alterados geram embeddings. Se essa etapa falhar (sem chave, sem internet), o resto do pipeline não é afetado e o índice anterior continua valendo.

- **Documentos (51 trechos):** seções deste README, descrições do dbt de cada tabela e coluna, comentários dos modelos e testes SQL, docstrings da ingestão e tabelas de referência. Só material que já é público aqui.
- **Embeddings:** Gemini `gemini-embedding-2`, plano grátis, 768 dimensões. Só trechos novos ou alterados são reenviados (hash do texto).
- **Índice e busca:** arquivo separado `dados/rag.duckdb`, para não disputar o banco com o pipeline, e similaridade de cosseno nativa do DuckDB, sem extensão. Abaixo de 0,55 de similaridade, o trecho não conta. Perguntas fora do escopo ficam em cerca de 0,51, e as do projeto acima de 0,60.
- **Avaliação:** 8 perguntas, uma delas fora do escopo, medindo separadamente se a **busca** achou o documento certo, se a resposta **cita** a fonte e se o **conteúdo** esperado aparece. Resultado em 01/12/2026: **8/8**. Na primeira rodada, a pergunta "por que consultar ano a ano?" falhou porque a explicação estava nas docstrings da ingestão, que ainda não eram indexadas.

## Agente híbrido: dados + documentação

Um roteador decide para onde vai cada pergunta:

| Rota | Quando | Quem responde |
|---|---|---|
| `sql` | só números ou rankings | agente de dados (texto para SQL) |
| `rag` | só motivo, regra, definição ou funcionamento | RAG sobre a documentação |
| `ambos` | número **e** explicação ("vende com desconto? por quê?") | os dois; uma última chamada junta: números da tabela, explicações com citação [n] |
| `fora` | nada a ver com o projeto | recusa, sem gastar consulta |

Nas perguntas mistas, o roteador também divide a pergunta em duas partes, uma para cada agente. A página web usa o agente híbrido e mostra a rota, a tabela e o SQL (quando há números) e os trechos citados (quando há explicação).

```powershell
.\.venv\Scripts\python.exe agente\hibrido.py "O Brasil vende ferro com desconto? Por que a diferença é tão grande?"
.\.venv\Scripts\python.exe agente\avaliar_hibrido.py
```

**Avaliação:** 13 perguntas (3 de número, 4 de documentação, 4 mistas e 2 fora do escopo), medindo se a **rota** está certa, se o **número** confere com um SQL de referência, se o **conteúdo** esperado aparece e se há **citação**. Resultado em 01/12/2026, com as 10 perguntas da época: **10/10**, em três rodadas. As 3 perguntas da ANM (CFEM) entraram depois e ainda não têm resultado registrado aqui.

## Próximos passos

- Nova fonte pública: ANTAQ (movimentação nos portos), também com download manual (o site bloqueia programas).
- Repetir o fluxo no Microsoft Fabric para comparar.

## Sobre

Projeto de estudo de engenharia de dados, governança e IA aplicada, feito só com dados públicos e ferramentas gratuitas.
