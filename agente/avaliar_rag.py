"""Avaliação do RAG: roda agente/perguntas_rag.json e mede as três partes que podem falhar.

Uso (na pasta AAMA-Dados):
    .\\.venv\\Scripts\\python.exe agente\\avaliar_rag.py

Métricas por pergunta:
- busca:    entre os trechos encontrados (top 4) está algum dos documentos esperados?
- citação:  a resposta cita a fonte com [n]?
- conteúdo: a resposta contém pelo menos um dos termos esperados?
Perguntas fora do escopo passam se a resposta disser que não encontrou na documentação.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perguntar  # noqa: E402
import rag  # noqa: E402

ARQUIVO = Path(__file__).resolve().parent / "perguntas_rag.json"
PAUSA_S = 4
RECUSA = "não encontrei"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    casos = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    chave = perguntar.carregar_chave()
    total = {"busca": 0, "citação": 0, "conteúdo": 0}
    aprovadas = n_escopo = 0

    for i, caso in enumerate(casos):
        if i:
            time.sleep(PAUSA_S)
        try:
            r = rag.responder(caso["pergunta"], chave)
        except Exception as e:
            print(f"ERRO  {caso['id']}: {e}")
            continue
        resposta = r["resposta"].lower()

        if caso.get("espera_recusa"):
            ok = RECUSA in resposta
            melhor = r["candidatos"][0]["similaridade"] if r["candidatos"] else 0
            print(f"{'OK   ' if ok else 'FALHA'} {caso['id']}: {'recusou' if ok else 'respondeu: ' + r['resposta'][:100]}"
                  f" (maior similaridade {melhor:.2f})")
            aprovadas += ok
            continue

        n_escopo += 1
        fontes = [f"{t['fonte']} | {t['secao']}" for t in r["candidatos"]]
        m = {
            "busca": any(esp.lower() in f.lower() for esp in caso["fontes_esperadas"] for f in fontes),
            "citação": bool(re.search(r"\[\d+\]", r["resposta"])),
            "conteúdo": any(t.lower() in resposta for t in caso["conteudo_esperado"]),
        }
        for k, v in m.items():
            total[k] += v
        ok = all(m.values())
        aprovadas += ok
        falhas = ", ".join(k for k, v in m.items() if not v)
        print(f"{'OK   ' if ok else 'FALHA'} {caso['id']}" + (f": falhou em {falhas} | trechos: {fontes[:2]} | "
                                                              f"resposta: {r['resposta'][:160]}" if not ok else ""))

    print(f"\n{aprovadas}/{len(casos)} aprovadas | busca {total['busca']}/{n_escopo} | "
          f"citação {total['citação']}/{n_escopo} | conteúdo {total['conteúdo']}/{n_escopo}")
    return 0 if aprovadas == len(casos) else 1


if __name__ == "__main__":
    sys.exit(main())
