"""Avaliação do agente: roda as perguntas de agente/perguntas_teste.json e confere com consultas de referência.

Uso (na pasta AAMA-Dados):
    .\\.venv\\Scripts\\python.exe agente\\avaliar.py              (todas)
    .\\.venv\\Scripts\\python.exe agente\\avaliar.py pelota_vs_finos

Cada pergunta tem uma consulta SQL de referência, escrita à mão. O valor esperado sai do banco na hora,
então os testes continuam válidos depois de cada atualização mensal. A pergunta passa se a tabela devolvida
pelo agente contém o valor esperado (números com 1% de tolerância; texto sem diferenciar maiúsculas).
Perguntas com "espera_recusa" passam se o agente não gera SQL.
Com "resposta_contem" (lista de termos), o texto da resposta também precisa ter ao menos um dos termos.
"""
from __future__ import annotations

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perguntar  # noqa: E402

ARQUIVO = Path(__file__).resolve().parent / "perguntas_teste.json"
TOLERANCIA = 0.01
PAUSA_S = 4          # folga entre perguntas por causa do limite do plano grátis


def numero(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    return None


def contem(esperado, linhas: list[tuple]) -> bool:
    celulas = [c for l in linhas for c in l]
    alvo = numero(esperado)
    if alvo is not None:
        for c in celulas:
            n = numero(c)
            if n is not None and abs(n - alvo) <= max(abs(alvo) * TOLERANCIA, 0.05):
                return True
        return False
    alvo_txt = str(esperado).strip().lower()
    return any(alvo_txt == str(c).strip().lower() for c in celulas if c is not None)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    casos = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    filtro = set(sys.argv[1:])
    if filtro:
        casos = [c for c in casos if c["id"] in filtro]

    agente = perguntar.Agente()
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
        segundos = time.time() - inicio

        if caso.get("espera_recusa"):
            ok = not r["sql"]
            detalhe = "recusou" if ok else f"gerou SQL: {r['sql'][:120]}"
        else:
            esperado = agente.consultar(caso["referencia"])[0][0]
            ok = contem(esperado, r["linhas"])
            detalhe = f"esperado {perguntar.formatar_valor(esperado)}"
            if not ok:
                detalhe += f" | agente devolveu {r['linhas'][:3]} | SQL: {r['sql']}"
            termos = caso.get("resposta_contem")
            if termos and not any(t.lower() in r["resposta"].lower() for t in termos):
                ok = False
                detalhe += f" | resposta sem nenhum de {termos}: {r['resposta'][:200]!r}"
        aprovadas += ok
        print(f"{'OK   ' if ok else 'FALHA'} {caso['id']} ({segundos:.0f} s): {detalhe}")

    print(f"\n{aprovadas}/{len(casos)} aprovadas")
    return 0 if aprovadas == len(casos) else 1


if __name__ == "__main__":
    sys.exit(main())
