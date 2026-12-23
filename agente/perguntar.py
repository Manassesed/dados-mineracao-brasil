"""Agente de perguntas: pergunta em português -> SQL nas tabelas testadas -> resposta com a tabela que a sustenta.

Uso (na pasta AAMA-Dados):
    .\\.venv\\Scripts\\python.exe agente\\perguntar.py "Quanto o Brasil exportou de cromita em 2026?"
    .\\.venv\\Scripts\\python.exe agente\\perguntar.py          (modo conversa; "sair" encerra)

A chave do Gemini vem da variável GEMINI_API_KEY ou do arquivo .env na raiz do projeto (fora do Git).

Segurança:
- o banco é aberto só para leitura e sem acesso a arquivos ou internet (enable_external_access=false);
- só é aceito um único comando SELECT;
- a consulta é interrompida depois de 30 s e no máximo 200 linhas são lidas.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
import time
from decimal import Decimal
from pathlib import Path

import duckdb
import requests

RAIZ = Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "aama_dados.duckdb"
MANIFESTO = RAIZ / "dbt" / "target" / "manifest.json"
LOG = RAIZ / "logs" / "perguntas.jsonl"

# Modelos que funcionaram com a chave grátis em 24/11/2026, em ordem de preferência.
MODELOS = [m.strip() for m in os.environ.get(
    "GEMINI_MODELOS", "gemini-3.5-flash-lite,gemini-flash-lite-latest,gemini-3.5-flash").split(",") if m.strip()]
URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

ESQUEMAS_PERMITIDOS = ("marts",)
TABELAS_EXTRAS = ("main.produtos_ncm",)
MAX_LINHAS = 200
TEMPO_MAX_S = 30
VALORES_DISTINTOS_MAX = 15
MESES_EXTENSO = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                 "setembro", "outubro", "novembro", "dezembro"]


# ---------------------------------------------------------------- configuração

def carregar_chave() -> str:
    chave = os.environ.get("GEMINI_API_KEY", "").strip()
    env = RAIZ / ".env"
    if not chave and env.exists():
        for linha in env.read_text(encoding="utf-8-sig").splitlines():
            nome, _, valor = linha.partition("=")
            if nome.strip() == "GEMINI_API_KEY":
                chave = valor.strip().strip('"').strip("'")
    if not chave:
        sys.exit("Falta a chave do Gemini. Crie o arquivo .env na pasta AAMA-Dados com a linha:\n"
                 "GEMINI_API_KEY=sua_chave   (gere em https://aistudio.google.com/apikey)")
    return chave


def conectar() -> duckdb.DuckDBPyConnection:
    if not BANCO.exists():
        sys.exit(f"Banco não encontrado: {BANCO}. Rode .\\executar.ps1 primeiro.")
    return duckdb.connect(str(BANCO), read_only=True,
                          config={"enable_external_access": False, "lock_configuration": True})


# ---------------------------------------------------------------- catálogo

def descricoes_dbt() -> dict[str, dict]:
    """Descrições de tabelas e colunas escritas no dbt (dbt/target/manifest.json)."""
    if not MANIFESTO.exists():
        return {}
    dados = json.loads(MANIFESTO.read_text(encoding="utf-8"))
    saida = {}
    for no in dados.get("nodes", {}).values():
        if no.get("resource_type") not in ("model", "seed"):
            continue
        nome = f"{no['schema']}.{no['name']}"
        saida[nome] = {
            "descricao": no.get("description", ""),
            "colunas": {c: v.get("description", "") for c, v in no.get("columns", {}).items()},
        }
    return saida


def montar_catalogo(con: duckdb.DuckDBPyConnection) -> tuple[str, list[str]]:
    """Texto com tabelas, colunas, tipos, descrições e valores possíveis, para o modelo escrever o SQL."""
    descr = descricoes_dbt()
    tabelas = [f"{s}.{t}" for s, t in con.execute(
        "select table_schema, table_name from information_schema.tables "
        f"where table_schema in ({','.join('?' * len(ESQUEMAS_PERMITIDOS))}) order by 1, 2",
        list(ESQUEMAS_PERMITIDOS)).fetchall()] + list(TABELAS_EXTRAS)

    partes = []
    for tabela in tabelas:
        info = descr.get(tabela, {})
        linhas = con.execute(f"select count(*) from {tabela}").fetchone()[0]
        partes.append(f"\n## {tabela}  ({linhas} linhas)\n{info.get('descricao', '')}".rstrip())
        for col, tipo in con.execute(f"select column_name, column_type from (describe {tabela})").fetchall():
            linha = f"- {col} ({tipo})"
            if info.get("colunas", {}).get(col):
                linha += f": {info['colunas'][col]}"
            if tipo == "VARCHAR":
                valores = [v for (v,) in con.execute(
                    f'select distinct "{col}" from {tabela} where "{col}" is not null order by 1 '
                    f"limit {VALORES_DISTINTOS_MAX + 1}").fetchall()]
                if len(valores) <= VALORES_DISTINTOS_MAX:
                    linha += f"  | valores: {', '.join(map(str, valores))}"
            elif tipo == "DATE":
                mi, ma = con.execute(f'select min("{col}"), max("{col}") from {tabela}').fetchone()
                linha += f"  | de {mi} a {ma}"
            partes.append(linha)
    return "\n".join(partes), tabelas


# ---------------------------------------------------------------- Gemini

def chamar_gemini(chave: str, instrucao: str, mensagem: str, json_saida: bool) -> str:
    corpo = {
        "systemInstruction": {"parts": [{"text": instrucao}]},
        "contents": [{"role": "user", "parts": [{"text": mensagem}]}],
        "generationConfig": {"temperature": 0},
    }
    if json_saida:
        corpo["generationConfig"]["responseMimeType"] = "application/json"

    ultimo_erro = ""
    for modelo in MODELOS:
        for tentativa in range(3):
            try:
                r = requests.post(URL_GEMINI.format(modelo=modelo), json=corpo, timeout=90,
                                  headers={"x-goog-api-key": chave})
            except requests.RequestException as e:
                ultimo_erro = f"{modelo}: {e}"
                time.sleep(3)
                continue
            if r.status_code == 200:
                partes = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                texto = "".join(p.get("text", "") for p in partes if not p.get("thought"))
                if texto.strip():
                    return texto
                ultimo_erro = f"{modelo}: resposta vazia"
                break
            ultimo_erro = f"{modelo}: HTTP {r.status_code} {r.text[:200]}"
            if r.status_code in (429, 500, 503):      # limite ou sobrecarga: espera e tenta de novo
                time.sleep(3 * (tentativa + 1))
                continue
            if r.status_code in (400, 401, 403) and "API key" in r.text:
                sys.exit(f"Chave do Gemini recusada: {r.text[:300]}")
            break                                      # 404 e outros: passa para o próximo modelo
    raise RuntimeError(f"Nenhum modelo do Gemini respondeu. Último erro: {ultimo_erro}")


INSTRUCAO_SQL = """Você é um analista de dados de uma mineradora exportadora de minério de ferro, cromita e manganês.
Recebe uma pergunta em português e escreve UMA consulta SQL (dialeto DuckDB) que a responde,
usando SOMENTE as tabelas do catálogo abaixo. Hoje é {hoje}.

Regras:
- Só SELECT (pode usar WITH). Sempre use o nome completo da tabela (ex.: marts.mart_preco_vs_dolar).
- Prefira as tabelas mart_* quando já respondem a pergunta; use fct_comercio_minerios_mensal só para cortes por país.
- Preço médio ou volume de um produto num mês (sem pedir por país): use mart_preco_vs_dolar ou
  mart_indicadores_mensais, que já têm a média ponderada. Nunca devolva uma linha por país ou por estado
  quando a pergunta pede um único valor ("quanto", "qual o total"): agregue com sum() numa linha só.
- Em médias de preço da tabela fct_comercio_minerios_mensal, exclua eh_lote_pequeno e eh_amostra, e
  pondere pelo peso: sum(fob_usd) / sum(toneladas). Se a mesma consulta traz volume e preço, o volume usa
  todas as linhas e o preço usa filtro: sum(fob_usd) filter (where not eh_lote_pequeno) /
  nullif(sum(toneladas) filter (where not eh_lote_pequeno), 0).
- Em perguntas de preço por mês (um mês, uma série ou maior/menor preço), use mart_preco_vs_dolar e inclua
  a coluna eh_volume_baixo no resultado (em mart_indicadores_mensais, a coluna <produto>_volume_baixo).
  Se a pergunta é sobre exportação de cromita, inclua também eh_sem_granel e toneladas, de mart_preco_vs_dolar.
- Em mart_sensibilidade_lote_pequeno, o preço de um produto (ex.: "a cromita") é nivel = 'produto'. Use
  nivel = 'tipo' só se a pergunta citar um tipo (ex.: pelota, finos, "outros minérios de cromo").
- Produção (toneladas produzidas, teor, quem produz) vem de mart_producao_anual, que é ANUAL (coluna ano).
  "Último ano" = max(ano) da tabela.
- mart_producao_anual tem uma linha por estado (uf). Para o Brasil, some todos os estados com sum();
  filtre uf SOMENTE se a pergunta citar um estado.
- Royalty / CFEM do Brasil vem de mart_cfem_mensal (já é o total nacional); por estado, de
  mart_cfem_estado_mensal, só se a pergunta falar em estados. Sempre exclua mes_incompleto = true de totais,
  médias e "último mês" (o último mês confiável é o maior mês com mes_incompleto = false). Traga sempre a
  coluna mes_incompleto no resultado. Para saber até quando a CFEM está
  completa, use mart_cfem_completude.
- "Últimos 12 meses" = exatamente 12 meses: mes > (select max(mes) from <tabela>) - interval 12 month.
  Inclua no resultado as colunas de_mes = min(mes) e ate_mes = max(mes) do período usado.
- "Exportação" é fluxo = 'export'; "importação" é fluxo = 'import'. Use os valores exatos listados no catálogo.
- "Último mês" ou "agora" é o mês mais recente com dado na tabela usada (use max(mes)), não o mês de hoje.
- Em mart_indicadores_mensais, para dados de comércio use só meses com comercio_publicado = true.
- Em mart_estado_porto_12m, a coluna uf é o estado de ORIGEM do minério, não o estado do porto. Chame-a de
  estado_origem no resultado (nunca só "estado").
- Sempre inclua no resultado a coluna de período (mes, ou de_mes/ate_mes) para a resposta poder citá-lo.
- Se a pergunta pede comparação ("quanto a mais", "diferença", "variação"), calcule no SQL a diferença
  absoluta e a percentual, além dos valores comparados.
- Arredonde valores para 2 casas, dê nomes claros às colunas e ordene o resultado de forma útil.
- Limite a no máximo 50 linhas.
- Não use palavras reservadas do DuckDB como nome de CTE ou apelido (pivot, unpivot, order, group, values,
  table, select, from, where, limit, qualify, summarize). Prefira nomes em português, como base ou resumo.
- Se a pergunta não puder ser respondida com estas tabelas, devolva sql vazio e explique o motivo.

Responda só em JSON: {{"sql": "...", "tabelas": ["esquema.tabela", ...], "raciocinio": "uma frase"}}

# Catálogo
{catalogo}
"""

INSTRUCAO_RESPOSTA = """Você explica dados de comércio exterior de minérios para a diretoria de uma mineradora.
Responda em português do Brasil, em no máximo 4 frases, usando SOMENTE os números do resultado da consulta.
- A primeira frase responde a pergunta diretamente (ex.: "Sim, ..." ou "A pelota valeu US$ 56/t (104%) a mais...").
- Diga sempre o período (mês e ano por extenso, ex.: "em outubro de 2026") e a unidade. Tire o período do
  resultado ou da pergunta; se não houver, use "{periodo_dados}". Nunca escreva um ano que não esteja aí.
- Não destaque preço de linhas com volume muito pequeno (poucas toneladas): ele não representa o mercado.
- Se um mês citado na resposta tem eh_volume_baixo (ou *_volume_baixo) = true, diga que o volume daquele mês
  foi baixo e que o preço é pouco representativo. Essa é a ressalva da resposta.
- Se um mês citado tem eh_sem_granel = true, diga que não houve embarque a granel naquele mês e que o preço é de
  lotes pequenos, pouco representativo do mercado. Se a resposta compara meses com e sem granel, diga que a
  diferença de preço vem do tipo de venda, não do mercado.
- Se um mês citado tem mes_incompleto = true (CFEM), diga que a ANM ainda não publicou esse mês por inteiro
  e que o valor não é definitivo; se o valor for zero, diga só que a ANM ainda não publicou os pagamentos
  do mês, sem dizer que não houve pagamento.
- Não cite nomes de colunas nem valores como true/false: escreva em português corrido.
- Formate números no padrão brasileiro (1.234,5). Não repita a tabela: cite só os 2 ou 3 números
  principais; a tabela completa é mostrada logo abaixo da sua resposta.
- Não invente números nem tendências que não estejam no resultado. Se o resultado não tiver nenhuma linha, diga isso.
- Interprete cada coluna pela descrição abaixo e não acrescente fatos de fora.
- Estado de origem (uf, estado_origem) é de onde vem o minério, não onde fica o porto. Escreva, por exemplo,
  "pelo porto de São Luís, com minério do Pará", e nunca "São Luís (Pará)".
- Inclua no máximo uma ressalva, e só se ela mudar a leitura do número desta pergunta (ex.: em comparação
  com o preço internacional, a diferença inclui frete e umidade). Na dúvida, não inclua ressalva.

Descrição das tabelas usadas:
{descricoes}
"""


# ---------------------------------------------------------------- SQL

def validar_sql(con: duckdb.DuckDBPyConnection, sql: str) -> None:
    comandos = con.extract_statements(sql)
    if len(comandos) != 1:
        raise ValueError(f"esperava 1 comando SQL, veio {len(comandos)}")
    if comandos[0].type != duckdb.StatementType.SELECT:
        raise ValueError(f"só consultas SELECT são permitidas (veio {comandos[0].type.name})")


def executar_sql(con: duckdb.DuckDBPyConnection, sql: str) -> tuple[list[str], list[tuple], bool]:
    validar_sql(con, sql)
    relogio = threading.Timer(TEMPO_MAX_S, con.interrupt)
    relogio.start()
    try:
        cur = con.execute(sql)
        colunas = [d[0] for d in cur.description]
        linhas = cur.fetchmany(MAX_LINHAS + 1)
    finally:
        relogio.cancel()
    return colunas, linhas[:MAX_LINHAS], len(linhas) > MAX_LINHAS


def formatar_valor(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "sim" if v else "não"
    if isinstance(v, (float, Decimal)):
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(v, int):
        return f"{v:,}".replace(",", ".")
    return str(v)


def tabela_texto(colunas: list[str], linhas: list[tuple], max_linhas: int = 30) -> str:
    celulas = [[formatar_valor(v) for v in l] for l in linhas[:max_linhas]]
    larguras = [max([len(c)] + [len(l[i]) for l in celulas]) for i, c in enumerate(colunas)]
    sep = "-+-".join("-" * w for w in larguras)
    saida = [" | ".join(c.ljust(w) for c, w in zip(colunas, larguras)), sep]
    for l in celulas:
        saida.append(" | ".join(
            v.rjust(w) if v[:1].isdigit() or v[:1] == "-" else v.ljust(w) for v, w in zip(l, larguras)))
    if len(linhas) > max_linhas:
        saida.append(f"... mais {len(linhas) - max_linhas} linhas")
    return "\n".join(saida)


def resultado_para_modelo(colunas: list[str], linhas: list[tuple], limite: int = 60) -> str:
    texto = [",".join(colunas)] + [",".join("" if v is None else str(v) for v in l) for l in linhas[:limite]]
    if len(linhas) > limite:
        texto.append(f"(mais {len(linhas) - limite} linhas omitidas)")
    return "\n".join(texto)


# ---------------------------------------------------------------- agente

def descrever_tabela(tabela: str, info: dict) -> str:
    """Descrição da tabela e das colunas, para o texto da resposta não interpretar coluna errado
    (ex.: uf é o estado de origem do minério, não o estado onde fica o porto)."""
    linhas = [f"- {tabela}: {info.get('descricao', '')}"]
    linhas += [f"    - {col}: {d}" for col, d in info.get("colunas", {}).items() if d]
    return "\n".join(linhas)


class Agente:
    """O banco é aberto só durante cada uso e fechado logo depois. Uma conexão aberta o tempo todo
    (por exemplo, com a página web ligada) trava o arquivo e faz a atualização mensal do pipeline falhar."""

    def __init__(self):
        self.chave = ""
        with conectar() as con:
            self.catalogo, self.tabelas = montar_catalogo(con)
            ultimo = con.execute("select max(mes) from marts.fct_comercio_minerios_mensal").fetchone()[0]
        self.descr = descricoes_dbt()
        self.periodo_dados = f"dados de comércio até {MESES_EXTENSO[ultimo.month - 1]} de {ultimo.year}" if ultimo else ""

    def consultar(self, sql: str) -> list[tuple]:
        """Consulta de apoio (referências da avaliação, frescor da página), com conexão aberta e fechada na hora."""
        with conectar() as con:
            return con.execute(sql).fetchall()

    def perguntar(self, pergunta: str) -> dict:
        self.chave = self.chave or carregar_chave()
        instrucao = INSTRUCAO_SQL.format(hoje=dt.date.today().isoformat(), catalogo=self.catalogo)
        mensagem = f"Pergunta: {pergunta}"
        plano, colunas, linhas, cortado, erro = {}, [], [], False, ""

        for tentativa in range(3):                      # 1 tentativa + 2 correções com a mensagem de erro
            bruto = chamar_gemini(self.chave, instrucao, mensagem, json_saida=True)
            try:
                plano = json.loads(bruto)
            except json.JSONDecodeError:
                erro = "a resposta não veio em JSON válido"
                mensagem = f"Pergunta: {pergunta}\nSua resposta anterior não era JSON válido. Responda só o JSON."
                continue
            sql = (plano.get("sql") or "").strip().rstrip(";")
            if not sql:
                return {"pergunta": pergunta, "resposta": plano.get("raciocinio") or "Não consigo responder com estes dados.",
                        "sql": "", "tabelas": [], "colunas": [], "linhas": []}
            try:
                with conectar() as con:
                    colunas, linhas, cortado = executar_sql(con, sql)
                erro = ""
                break
            except Exception as e:                      # erro de SQL: devolve ao modelo para corrigir
                erro = str(e).splitlines()[0][:400]
                mensagem = (f"Pergunta: {pergunta}\n\nSeu SQL anterior:\n{sql}\n\nDeu este erro no DuckDB:\n{erro}\n"
                            "Corrija e responda de novo no mesmo formato JSON.")
        if erro:
            raise RuntimeError(f"Não consegui montar uma consulta válida: {erro}\nÚltimo SQL tentado:\n{sql}")

        tabelas = [t for t in plano.get("tabelas", []) if t in self.tabelas] or \
                  [t for t in self.tabelas if t in sql]
        descricoes = "\n".join(descrever_tabela(t, self.descr.get(t, {})) for t in tabelas)
        resposta = chamar_gemini(
            self.chave, INSTRUCAO_RESPOSTA.format(descricoes=descricoes or "(sem descrição)",
                                                  periodo_dados=self.periodo_dados),
            f"Pergunta: {pergunta}\n\nSQL usado:\n{sql}\n\nResultado ({len(linhas)} linhas"
            f"{', cortado' if cortado else ''}):\n{resultado_para_modelo(colunas, linhas)}",
            json_saida=False).strip()

        return {"pergunta": pergunta, "resposta": resposta, "sql": sql, "tabelas": tabelas,
                "colunas": colunas, "linhas": linhas, "cortado": cortado}


def registrar(resultado: dict, segundos: float, erro: str = "") -> None:
    try:
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "quando": dt.datetime.now().isoformat(timespec="seconds"),
                "pergunta": resultado.get("pergunta"), "rota": resultado.get("rota", "sql"), "sql": resultado.get("sql"),
                "fontes_rag": resultado.get("fontes_rag"),
                "tabelas": resultado.get("tabelas"), "linhas": len(resultado.get("linhas", [])),
                "resposta": resultado.get("resposta"), "segundos": round(segundos, 1), "erro": erro,
            }, ensure_ascii=False) + "\n")
    except OSError:
        pass


def mostrar(r: dict, ver_sql: bool) -> None:
    print("\n" + r["resposta"] + "\n")
    if r["linhas"]:
        print(tabela_texto(r["colunas"], r["linhas"]))
        if r.get("cortado"):
            print(f"(resultado cortado em {MAX_LINHAS} linhas)")
    if r["tabelas"]:
        print(f"\nFonte: {', '.join(r['tabelas'])} (tabelas testadas pelo dbt)")
    if ver_sql and r["sql"]:
        print("\nSQL:\n" + r["sql"])
    print()


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    p = argparse.ArgumentParser(description="Pergunte em português sobre os dados de mineração.")
    p.add_argument("pergunta", nargs="*", help="a pergunta; sem ela, abre o modo conversa")
    p.add_argument("--sem-sql", action="store_true", help="não mostra o SQL usado")
    p.add_argument("--catalogo", action="store_true", help="mostra o catálogo enviado ao modelo e sai")
    args = p.parse_args()

    agente = Agente()
    if args.catalogo:
        print(agente.catalogo)
        return

    perguntas = [" ".join(args.pergunta)] if args.pergunta else None
    if perguntas is None:
        print("Pergunte sobre exportação de minério de ferro, cromita e manganês, dólar e preço internacional.")
        print('Digite "sair" para encerrar.\n')

    while True:
        if perguntas is not None:
            if not perguntas:
                break
            pergunta = perguntas.pop()
        else:
            try:
                pergunta = input("Pergunta> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if pergunta.lower() in ("sair", "exit", "quit"):
                break
            if not pergunta:
                continue
        inicio = time.time()
        try:
            r = agente.perguntar(pergunta)
            mostrar(r, ver_sql=not args.sem_sql)
            registrar(r, time.time() - inicio)
        except Exception as e:
            print(f"\nErro: {e}\n")
            registrar({"pergunta": pergunta}, time.time() - inicio, erro=str(e))


if __name__ == "__main__":
    main()
