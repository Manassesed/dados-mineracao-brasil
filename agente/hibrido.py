"""Agente híbrido: um roteador decide se a pergunta vai para o SQL, para o RAG ou para os dois.

Uso (na pasta AAMA-Dados):
    .\\.venv\\Scripts\\python.exe agente\\hibrido.py "O Brasil vende ferro com desconto? Por que a diferença é tão grande?"

Rotas:
- sql:   números (preço, volume, participação, dólar, chuva, rankings)   -> perguntar.py (texto -> SQL)
- rag:   regras, motivos, definições, decisões, como o projeto funciona   -> rag.py (documentação com citação)
- ambos: a pergunta pede um número E uma explicação -> os dois, e uma última chamada junta as respostas
- fora:  nada a ver com o projeto -> recusa sem gastar consulta

Por que um roteador: cada técnica erra de um jeito quando usada fora do lugar. O SQL não sabe o motivo de uma
regra, e o RAG não tem o número do mês (a documentação envelhece). O roteador também divide a pergunta mista
em duas perguntas simples, uma para cada agente.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perguntar  # noqa: E402
import rag  # noqa: E402

ROTAS = ("sql", "rag", "ambos", "fora")

INSTRUCAO_ROTEADOR = """Você é o roteador de um assistente sobre exportação e produção brasileira de minério de ferro,
cromita e manganês, com dois especialistas:
- sql: consulta um banco com números mensais de exportação e importação (toneladas, valor FOB, preço por
  tonelada, países, estados, portos, tipos como pelota e finos), produção anual por estado e royalty da
  mineração (CFEM) por mês e estado, ambos da ANM, preço internacional do ferro (FMI), dólar,
  chuva, alertas de câmbio e a análise de sensibilidade do corte de lote pequeno.
- rag: lê a documentação do projeto: por que cada regra existe (amostra, lote pequeno), como os dados são
  buscados e testados, o que cada tabela significa, alertas já conferidos e o motivo, decisões e como rodar.

Classifique a pergunta:
- "sql" se pede só números ou rankings;
- "rag" se pede só explicação, motivo, definição, regra ou funcionamento;
- "ambos" se pede um número E o motivo ou a explicação dele;
- "fora" se não tem relação com o projeto.
Em "ambos", escreva pergunta_sql (só a parte numérica) e pergunta_rag (só a parte de explicação).
Em "sql" ou "rag", repita a pergunta original no campo correspondente e deixe o outro vazio.

Responda só em JSON: {"rota": "...", "pergunta_sql": "...", "pergunta_rag": "...", "motivo": "uma frase"}"""

INSTRUCAO_JUNCAO = """Você junta duas respostas para a diretoria de uma exportadora de minério, em português do Brasil,
em no máximo 5 frases.
- Números: use SOMENTE os do resultado da consulta (parte A), com período e unidade, no padrão brasileiro.
  Frases só com números da parte A não levam [n]: a fonte deles é a tabela, mostrada abaixo da resposta.
- Explicações e motivos: use SOMENTE os trechos de documentação (parte B) e cite cada trecho com colchetes
  separados, ex.: [1] ou [1][4] (nunca [1, 4]).
- Comece respondendo a pergunta diretamente. Não invente nada que não esteja em A ou B.
- Se a parte B não explicar o motivo, diga que a documentação do projeto não traz essa explicação."""


def rotear(chave: str, pergunta: str) -> dict:
    bruto = perguntar.chamar_gemini(chave, INSTRUCAO_ROTEADOR, f"Pergunta: {pergunta}", json_saida=True)
    try:
        plano = json.loads(bruto)
    except json.JSONDecodeError:
        plano = {}
    rota = plano.get("rota") if plano.get("rota") in ROTAS else "ambos"     # na dúvida, consulta os dois
    plano["rota"] = rota
    plano["pergunta_sql"] = (plano.get("pergunta_sql") or "").strip() or (pergunta if rota in ("sql", "ambos") else "")
    plano["pergunta_rag"] = (plano.get("pergunta_rag") or "").strip() or (pergunta if rota in ("rag", "ambos") else "")
    return plano


class AgenteHibrido:
    def __init__(self):
        self.sql = perguntar.Agente()
        self.chave = perguntar.carregar_chave()
        self.sql.chave = self.chave

    def perguntar(self, pergunta: str) -> dict:
        plano = rotear(self.chave, pergunta)
        rota = plano["rota"]
        saida = {"pergunta": pergunta, "rota": rota, "motivo_rota": plano.get("motivo", ""),
                 "pergunta_sql": plano["pergunta_sql"], "pergunta_rag": plano["pergunta_rag"],
                 "sql": None, "rag": None, "resposta": ""}

        if rota == "fora":
            saida["resposta"] = ("Essa pergunta está fora do que este assistente cobre: exportação de minério de ferro, "
                                 "cromita e manganês, dólar, preço internacional e a documentação do projeto.")
            return saida
        if rota in ("sql", "ambos"):
            saida["sql"] = self.sql.perguntar(plano["pergunta_sql"])
        if rota in ("rag", "ambos"):
            saida["rag"] = rag.responder(plano["pergunta_rag"], self.chave)

        if rota == "sql":
            saida["resposta"] = saida["sql"]["resposta"]
        elif rota == "rag":
            saida["resposta"] = saida["rag"]["resposta"]
        else:
            saida["resposta"] = self._juntar(pergunta, saida["sql"], saida["rag"])
        return saida

    def _juntar(self, pergunta: str, r_sql: dict, r_rag: dict) -> str:
        tabela = perguntar.resultado_para_modelo(r_sql["colunas"], r_sql["linhas"], limite=30) if r_sql["linhas"] else "(sem linhas)"
        trechos = "\n\n".join(f"[{i}] ({t['fonte']} | {t['secao']})\n{t['texto']}"
                              for i, t in enumerate(r_rag["trechos"], 1)) or "(nenhum trecho relevante)"
        mensagem = (f"Pergunta: {pergunta}\n\nParte A, resultado da consulta:\n"
                    f"Resposta do agente de dados: {r_sql['resposta']}\nTabela:\n{tabela}\n\n"
                    f"Parte B, trechos de documentação:\n{trechos}")
        return perguntar.chamar_gemini(self.chave, INSTRUCAO_JUNCAO, mensagem, json_saida=False).strip()


def mostrar(r: dict) -> None:
    print(f"\n[rota: {r['rota']}] {r['motivo_rota']}")
    print("\n" + r["resposta"] + "\n")
    if r["sql"] and r["sql"]["linhas"]:
        print(perguntar.tabela_texto(r["sql"]["colunas"], r["sql"]["linhas"], max_linhas=12))
        print(f"Fonte dos números: {', '.join(r['sql']['tabelas'])}")
    if r["rag"] and r["rag"]["trechos"]:
        print("Fontes das explicações:")
        for i, t in enumerate(r["rag"]["trechos"], 1):
            print(f"  [{i}] {t['fonte']} | {t['secao']}")
    print()


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    if len(sys.argv) < 2:
        sys.exit('Uso: agente\\hibrido.py "sua pergunta"')
    inicio = time.time()
    r = AgenteHibrido().perguntar(" ".join(sys.argv[1:]))
    mostrar(r)
    print(f"({time.time() - inicio:.0f} s)")


if __name__ == "__main__":
    main()
