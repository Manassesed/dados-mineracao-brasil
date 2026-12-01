"""Avaliação do agente híbrido: roda agente/perguntas_hibrido.json.

Uso (na pasta AAMA-Dados):
    .\\.venv\\Scripts\\python.exe agente\\avaliar_hibrido.py

Métricas por pergunta:
- rota:     o roteador escolheu uma das rotas aceitas (sql, rag, ambos ou fora)?
- número:   (quando há SQL de referência) a tabela do agente de dados contém o valor esperado (1% de tolerância)?
- conteúdo: (quando há termos esperados) a resposta final contém pelo menos um deles?
- citação:  (rotas rag e ambos) a resposta final cita a documentação com [n]?
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import avaliar  # noqa: E402  (reaproveita a comparação de valores com tolerância)
import hibrido  # noqa: E402

ARQUIVO = Path(__file__).resolve().parent / "perguntas_hibrido.json"
PAUSA_S = 4


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    casos = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    agente = hibrido.AgenteHibrido()
    contagem = {"rota": [0, 0], "número": [0, 0], "conteúdo": [0, 0], "citação": [0, 0]}
    aprovadas = 0

    for i, caso in enumerate(casos):
        if i:
            time.sleep(PAUSA_S)
        inicio = time.time()
        try:
            r = agente.perguntar(caso["pergunta"])
        except Exception as e:
            print(f"ERRO  {caso['id']}: {e}")
            continue
        m = {"rota": r["rota"] in caso["rotas_aceitas"]}
        if caso.get("referencia"):
            esperado = agente.sql.consultar(caso["referencia"])[0][0]
            linhas = r["sql"]["linhas"] if r["sql"] else []
            m["número"] = avaliar.contem(esperado, linhas)
        if caso.get("conteudo_esperado"):
            m["conteúdo"] = any(t.lower() in r["resposta"].lower() for t in caso["conteudo_esperado"])
        if r["rota"] in ("rag", "ambos") and "rag" in caso["rotas_aceitas"] + (["rag"] if "ambos" in caso["rotas_aceitas"] else []):
            m["citação"] = bool(re.search(r"\[\d+\]", r["resposta"]))
        for k, v in m.items():
            contagem[k][0] += v
            contagem[k][1] += 1
        ok = all(m.values())
        aprovadas += ok
        detalhe = "" if ok else (f": falhou em {', '.join(k for k, v in m.items() if not v)} | rota {r['rota']} "
                                 f"| resposta: {r['resposta'][:150]}")
        print(f"{'OK   ' if ok else 'FALHA'} {caso['id']} [{r['rota']}] ({time.time() - inicio:.0f} s){detalhe}")

    resumo = " | ".join(f"{k} {a}/{n}" for k, (a, n) in contagem.items() if n)
    print(f"\n{aprovadas}/{len(casos)} aprovadas | {resumo}")
    return 0 if aprovadas == len(casos) else 1


if __name__ == "__main__":
    sys.exit(main())
