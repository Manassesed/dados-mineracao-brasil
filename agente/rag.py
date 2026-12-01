"""RAG sobre a documentação do projeto: perguntas de "por quê" e "como" respondidas com citação da fonte.

Uso (na pasta AAMA-Dados):
    .\\.venv\\Scripts\\python.exe agente\\rag.py --indexar        (lê os documentos e gera os embeddings)
    .\\.venv\\Scripts\\python.exe agente\\rag.py "Por que lotes abaixo de 10 t ficam fora da média?"
    .\\.venv\\Scripts\\python.exe agente\\rag.py --buscar "lote pequeno"   (só mostra os trechos encontrados)

Diferença para o agente de SQL (perguntar.py):
- perguntar.py responde NÚMEROS: a IA escreve uma consulta e o banco calcula.
- rag.py responde CONHECIMENTO EM TEXTO: regras, motivos, decisões. Busca os trechos de documento mais
  parecidos com a pergunta e a IA responde só com eles, citando a fonte.

Etapas:
1. Trechos: seções do README, descrições do dbt (tabelas e colunas), comentários dos modelos, testes SQL,
   docstrings da ingestão e as tabelas de referência (seeds). Só material que já é público no repositório.
2. Embeddings: Gemini (gemini-embedding-2, plano grátis), 768 dimensões. Só trechos novos ou alterados
   são enviados (o texto de cada trecho tem um hash).
3. Índice: dados/rag.duckdb, separado do banco do pipeline para não disputar o arquivo.
4. Busca: similaridade de cosseno (list_cosine_similarity, nativa do DuckDB, sem extensão).
5. Resposta: a IA só pode usar os trechos encontrados e cita [n] em cada afirmação. Sem trecho
   relevante, responde que não encontrou nos documentos.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import duckdb
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perguntar  # noqa: E402  (chave e chamada do Gemini)

RAIZ = perguntar.RAIZ
INDICE = RAIZ / "dados" / "rag.duckdb"
MODELO_EMBEDDING = "gemini-embedding-2"
DIMENSOES = 768
URL_EMBEDDING = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:embedContent"
TAMANHO_MAX = 1500        # caracteres por trecho; seções maiores são quebradas em parágrafos
TOP_K = 4
SIMILARIDADE_MIN = 0.55   # abaixo disso o trecho não é considerado relevante (calibrado com avaliar_rag.py)


# ---------------------------------------------------------------- 1. trechos

def _quebrar(texto: str) -> list[str]:
    """Quebra um texto longo em pedaços de até TAMANHO_MAX, respeitando parágrafos."""
    if len(texto) <= TAMANHO_MAX:
        return [texto]
    pedacos, atual = [], ""
    for par in re.split(r"\n\s*\n", texto):
        if atual and len(atual) + len(par) + 2 > TAMANHO_MAX:
            pedacos.append(atual)
            atual = ""
        atual = f"{atual}\n\n{par}" if atual else par
    if atual:
        pedacos.append(atual)
    return pedacos


def trechos_readme() -> list[dict]:
    texto = (RAIZ / "README.md").read_text(encoding="utf-8")
    saida, titulo, linhas = [], "Introdução", []

    def fechar():
        corpo = "\n".join(linhas).strip()
        if corpo:
            for i, p in enumerate(_quebrar(corpo)):
                saida.append({"fonte": "README.md", "secao": titulo + (f" (parte {i + 1})" if i else ""),
                              "texto": f"{titulo}\n{p}"})

    dentro_codigo = False
    for linha in texto.splitlines():
        if linha.startswith("```"):
            dentro_codigo = not dentro_codigo
        if not dentro_codigo and re.match(r"^#{1,3} ", linha):
            fechar()
            titulo, linhas = linha.lstrip("# ").strip(), []
        else:
            linhas.append(linha)
    fechar()
    return saida


def trechos_dbt() -> list[dict]:
    """Uma descrição por tabela (com as colunas) a partir do manifest do dbt."""
    if not perguntar.MANIFESTO.exists():
        return []
    manifesto = json.loads(perguntar.MANIFESTO.read_text(encoding="utf-8"))
    saida = []
    for no in manifesto.get("nodes", {}).values():
        if no.get("resource_type") not in ("model", "seed") or not no.get("description"):
            continue
        partes = [f"Tabela {no['schema']}.{no['name']}: {no['description']}"]
        uso = (no.get("meta") or {}).get("uso") or (no.get("config", {}).get("meta") or {}).get("uso")
        if uso:
            partes.append(f"Uso: {uso}")
        for col, info in no.get("columns", {}).items():
            if info.get("description"):
                partes.append(f"- {col}: {info['description']}")
        for i, p in enumerate(_quebrar("\n".join(partes))):
            saida.append({"fonte": f"dbt: {no['schema']}.{no['name']}", "secao": "descrição" + (f" (parte {i + 1})" if i else ""),
                          "texto": p})
    return saida


def trechos_sql() -> list[dict]:
    """Comentários no topo dos modelos e testes SQL: é onde está o motivo de cada regra."""
    saida = []
    for arq in sorted((RAIZ / "dbt").glob("**/*.sql")):
        if "target" in arq.parts or "dbt_packages" in arq.parts:
            continue
        comentarios = []
        for linha in arq.read_text(encoding="utf-8").splitlines():
            l = linha.strip()
            if l.startswith("--"):
                comentarios.append(l.lstrip("- ").strip())
            elif l.startswith("{#"):
                comentarios.append(l.strip("{#-} ").strip())
            elif l and not l.startswith("{{") and not l.startswith("{%"):
                break
        # Comentários dentro do corpo (ex.: regras ao lado da coluna) também explicam decisões.
        internos = [l.strip().lstrip("- ").strip() for l in arq.read_text(encoding="utf-8").splitlines()
                    if l.strip().startswith("--") and l.strip().lstrip("- ").strip() not in comentarios]
        texto = " ".join(c for c in comentarios + internos if c)
        if len(texto) > 40:
            rel = arq.relative_to(RAIZ).as_posix()
            saida.append({"fonte": rel, "secao": "comentários", "texto": f"Arquivo {arq.stem}: {texto}"})
    return saida


def trechos_python() -> list[dict]:
    """Docstrings dos scripts de ingestão e exportação: explicam como e por que os dados são buscados
    (ex.: a consulta ano a ano no Comex Stat). O código do agente fica de fora: é sobre a IA, não sobre os dados."""
    import ast
    saida = []
    for arq in sorted((RAIZ / "ingestao").glob("*.py")):
        arvore = ast.parse(arq.read_text(encoding="utf-8"))
        rel = arq.relative_to(RAIZ).as_posix()
        doc = ast.get_docstring(arvore)
        if doc:
            saida.append({"fonte": rel, "secao": "módulo", "texto": f"Script {arq.name}: {doc}"})
        for no in ast.walk(arvore):
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(no)
                if doc and len(doc) > 60:
                    saida.append({"fonte": rel, "secao": f"função {no.name}",
                                  "texto": f"Script {arq.name}, função {no.name}: {doc}"})
    return saida


def trechos_seeds() -> list[dict]:
    saida = []
    conferidos = RAIZ / "dbt" / "seeds" / "alertas_dolar_conferidos.csv"
    if conferidos.exists():
        with conferidos.open(encoding="utf-8") as f:
            for l in csv.DictReader(f):
                saida.append({"fonte": "dbt/seeds/alertas_dolar_conferidos.csv", "secao": l["data"],
                              "texto": (f"Alerta do dólar conferido em {l['conferido_em']}: o salto de {l['data']} foi "
                                        f"{l['conclusao']}. Motivo: {l['motivo']} Fonte da conferência: {l['fonte']}.")})
    ncm = RAIZ / "dbt" / "seeds" / "produtos_ncm.csv"
    if ncm.exists():
        with ncm.open(encoding="utf-8") as f:
            linhas = [f"NCM {l['ncm']}: {l['produto']}, {l['subproduto']}" for l in csv.DictReader(f)]
        saida.append({"fonte": "dbt/seeds/produtos_ncm.csv", "secao": "tabela de produtos",
                      "texto": "Códigos NCM dos produtos analisados:\n" + "\n".join(linhas)})
    return saida


def coletar_trechos() -> list[dict]:
    todos = trechos_readme() + trechos_dbt() + trechos_sql() + trechos_python() + trechos_seeds()
    for t in todos:
        t["hash"] = hashlib.sha1(t["texto"].encode("utf-8")).hexdigest()
        t["id"] = hashlib.sha1(f"{t['fonte']}|{t['secao']}".encode("utf-8")).hexdigest()[:12]
    # Um id por trecho: se duas seções tiverem o mesmo nome, numera.
    vistos: dict[str, int] = {}
    for t in todos:
        n = vistos.get(t["id"], 0)
        vistos[t["id"]] = n + 1
        if n:
            t["id"] = f"{t['id']}-{n}"
    return todos


# ---------------------------------------------------------------- 2. embeddings

def embedding(chave: str, texto: str, tarefa: str) -> list[float]:
    corpo = {"content": {"parts": [{"text": texto}]}, "taskType": tarefa, "outputDimensionality": DIMENSOES}
    for tentativa in range(4):
        r = requests.post(URL_EMBEDDING.format(modelo=MODELO_EMBEDDING), json=corpo, timeout=60,
                          headers={"x-goog-api-key": chave})
        if r.status_code == 200:
            return r.json()["embedding"]["values"]
        if r.status_code in (429, 500, 503):
            time.sleep(5 * (tentativa + 1))
            continue
        raise RuntimeError(f"Embedding recusado: HTTP {r.status_code} {r.text[:200]}")
    raise RuntimeError("Embedding: limite de uso do plano grátis; tente de novo em alguns minutos.")


# ---------------------------------------------------------------- 3. índice

def abrir_indice(leitura: bool = False) -> duckdb.DuckDBPyConnection:
    if leitura:
        if not INDICE.exists():
            sys.exit("Índice não encontrado. Rode primeiro: .\\.venv\\Scripts\\python.exe agente\\rag.py --indexar")
        return duckdb.connect(str(INDICE), read_only=True)
    con = duckdb.connect(str(INDICE))
    con.execute(f"""create table if not exists trechos (
        id varchar primary key, fonte varchar, secao varchar, texto varchar, hash varchar,
        vetor float[{DIMENSOES}], modelo varchar, indexado_em timestamp)""")
    return con


def indexar() -> None:
    chave = perguntar.carregar_chave()
    trechos = coletar_trechos()
    with abrir_indice() as con:
        existentes = dict(con.execute("select id, hash from trechos where modelo = ?", [MODELO_EMBEDDING]).fetchall())
        novos = [t for t in trechos if existentes.get(t["id"]) != t["hash"]]
        removidos = set(existentes) - {t["id"] for t in trechos}
        print(f"{len(trechos)} trechos: {len(novos)} novos ou alterados, {len(removidos)} removidos, "
              f"{len(trechos) - len(novos)} sem mudança.")
        for i, t in enumerate(novos, 1):
            vetor = embedding(chave, f"{t['fonte']} | {t['secao']}\n{t['texto']}", "RETRIEVAL_DOCUMENT")
            con.execute("delete from trechos where id = ?", [t["id"]])
            con.execute("insert into trechos values (?, ?, ?, ?, ?, ?, ?, now())",
                        [t["id"], t["fonte"], t["secao"], t["texto"], t["hash"], vetor, MODELO_EMBEDDING])
            print(f"  {i}/{len(novos)} {t['fonte']} | {t['secao']}")
            time.sleep(0.7)                                   # folga para o limite por minuto do plano grátis
        if removidos:
            con.execute(f"delete from trechos where id in ({','.join('?' * len(removidos))})", list(removidos))
        total = con.execute("select count(*) from trechos").fetchone()[0]
    print(f"Índice pronto: {total} trechos em {INDICE.relative_to(RAIZ)}")


# ---------------------------------------------------------------- 4. busca

def buscar(chave: str, pergunta: str, k: int = TOP_K) -> list[dict]:
    vetor = embedding(chave, pergunta, "RETRIEVAL_QUERY")
    with abrir_indice(leitura=True) as con:
        linhas = con.execute(f"""
            select id, fonte, secao, texto, list_cosine_similarity(vetor, ?::float[{DIMENSOES}]) as similaridade
            from trechos order by similaridade desc limit ?""", [vetor, k]).fetchall()
    return [dict(zip(("id", "fonte", "secao", "texto", "similaridade"), l)) for l in linhas]


# ---------------------------------------------------------------- 5. resposta

INSTRUCAO_RAG = """Você responde perguntas sobre um projeto de dados de exportação de minérios (ferro, cromita e
manganês), em português do Brasil, usando SOMENTE os trechos de documentação abaixo.
- Cite a fonte de cada afirmação com o número do trecho entre colchetes, ex.: [1] ou [2][3].
- Se os trechos não respondem a pergunta, diga apenas: "Não encontrei isso na documentação do projeto."
  Não complete com conhecimento de fora.
- Seja direto: no máximo 5 frases.
- Só se a pergunta pedir um número de mercado atual (preço, volume, participação), termine com a frase:
  "Para o número atualizado, use o agente de dados (perguntar.py)." Nos outros casos, não mencione isso.
"""


def responder(pergunta: str, chave: str | None = None) -> dict:
    chave = chave or perguntar.carregar_chave()
    encontrados = buscar(chave, pergunta)
    relevantes = [t for t in encontrados if t["similaridade"] >= SIMILARIDADE_MIN]
    if not relevantes:
        return {"pergunta": pergunta, "resposta": "Não encontrei isso na documentação do projeto.",
                "trechos": [], "candidatos": encontrados}
    contexto = "\n\n".join(f"[{i}] ({t['fonte']} | {t['secao']})\n{t['texto']}" for i, t in enumerate(relevantes, 1))
    resposta = perguntar.chamar_gemini(chave, INSTRUCAO_RAG, f"Trechos:\n{contexto}\n\nPergunta: {pergunta}",
                                       json_saida=False).strip()
    return {"pergunta": pergunta, "resposta": resposta, "trechos": relevantes, "candidatos": encontrados}


def mostrar(r: dict) -> None:
    print("\n" + r["resposta"] + "\n")
    if r["trechos"]:
        print("Fontes:")
        for i, t in enumerate(r["trechos"], 1):
            print(f"  [{i}] {t['fonte']} | {t['secao']}  (similaridade {t['similaridade']:.2f})")
    print()


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    p = argparse.ArgumentParser(description="Perguntas sobre a documentação do projeto (RAG).")
    p.add_argument("pergunta", nargs="*")
    p.add_argument("--indexar", action="store_true", help="lê os documentos e atualiza o índice")
    p.add_argument("--buscar", action="store_true", help="só mostra os trechos encontrados, sem gerar resposta")
    p.add_argument("--trechos", action="store_true", help="lista os trechos que seriam indexados e sai")
    args = p.parse_args()

    if args.trechos:
        for t in coletar_trechos():
            print(f"{t['id']}  {t['fonte']} | {t['secao']}  ({len(t['texto'])} caracteres)")
        return
    if args.indexar:
        indexar()
        return
    if not args.pergunta:
        p.error("informe a pergunta, ou use --indexar")
    pergunta = " ".join(args.pergunta)
    if args.buscar:
        for t in buscar(perguntar.carregar_chave(), pergunta):
            print(f"{t['similaridade']:.3f}  {t['fonte']} | {t['secao']}\n       {t['texto'][:160]!r}")
        return
    mostrar(responder(pergunta))


if __name__ == "__main__":
    main()
