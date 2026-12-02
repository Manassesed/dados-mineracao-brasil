"""Página web do agente de perguntas (Streamlit, só no próprio PC).

Uso (na pasta AAMA-Dados):
    .\\.venv\\Scripts\\streamlit.exe run agente\\app.py
Abre em http://localhost:8501
"""
from __future__ import annotations

import datetime as dt
import sys
import time
from decimal import Decimal
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hibrido  # noqa: E402
import perguntar  # noqa: E402

st.set_page_config(page_title="Minérios: pergunte aos dados", page_icon="⛏️", layout="wide")

# O Streamlit declara a página como inglês e o Chrome "traduz" o português (ex.: "o SQL usado" -> "o SQL usaram").
# Marca a página como pt-BR e desliga a tradução automática.
st.iframe("""<script>
const d = window.parent.document.documentElement;
d.setAttribute('lang', 'pt-BR'); d.setAttribute('translate', 'no'); d.classList.add('notranslate');
if (!window.parent.document.querySelector('meta[name=google]')) {
  const m = window.parent.document.createElement('meta'); m.name = 'google'; m.content = 'notranslate';
  window.parent.document.head.appendChild(m);
}
</script>""", height=1)

EXEMPLOS = [
    "O Brasil vende minério de ferro com desconto em relação ao preço internacional? Por que a diferença é tão grande?",
    "Quanto a pelota vale a mais que os finos por tonelada no último mês?",
    "Para quais países o Brasil exportou cromita nos últimos 12 meses?",
    "Como o preço do manganês exportado variou mês a mês em 2026?",
    "Por que envios abaixo de 10 toneladas ficam fora do preço médio?",
    "Quanto o dólar variou em 26 de outubro de 2026 e isso foi erro nos dados?",
    "Quais estados mais produziram minério de ferro em 2025?",
    "Quanto o minério de ferro pagou de CFEM por mês em 2026?",
]

ROTULO_ROTA = {
    "sql": "📊 Dados: a IA escreveu uma consulta e o banco calculou",
    "rag": "📄 Documentação: resposta com trechos citados",
    "ambos": "📊 + 📄 Dados e documentação: números do banco, explicação da documentação",
    "fora": "🚫 Fora do escopo",
}

COR = "#B4532A"   # óxido de ferro
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


# ---------------------------------------------------------------- estado

def agente() -> hibrido.AgenteHibrido | None:
    if "agente" not in st.session_state:
        try:
            st.session_state.agente = hibrido.AgenteHibrido()
        except SystemExit as e:          # chave ou banco ausentes
            st.error(str(e))
            return None
    return st.session_state.agente


def frescor(a: hibrido.AgenteHibrido) -> dict:
    if "frescor" not in st.session_state:
        a = a.sql
        st.session_state.frescor = {
            "Comércio (Comex Stat)": a.consultar(
                "select max(mes) from marts.mart_indicadores_mensais where comercio_publicado")[0][0],
            "Preço internacional (FMI)": a.consultar(
                "select max(mes) from marts.mart_ferro_brasil_vs_mundo")[0][0],
            "Dólar (Banco Central)": a.consultar(
                "select max(mes) from marts.mart_indicadores_mensais where brl_por_usd_medio is not null")[0][0],
            "CFEM completa (ANM)": a.consultar(
                "select max(mes) from marts.mart_cfem_completude where not mes_incompleto")[0][0],
            "Produção anual (ANM)": a.consultar("select max(ano) from marts.mart_producao_anual")[0][0],
        }
    return st.session_state.frescor


# ---------------------------------------------------------------- tabela e gráfico

def para_df(colunas: list[str], linhas: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame(linhas, columns=colunas)
    for c in df.columns:
        if df[c].map(lambda v: isinstance(v, Decimal)).any():
            df[c] = df[c].astype(float)
        elif df[c].map(lambda v: isinstance(v, int) and not isinstance(v, bool) and abs(v) > 2**53).any():
            df[c] = df[c].astype(float)
    return df


def grafico(df: pd.DataFrame) -> alt.Chart | None:
    """Linha quando há meses; barras quando há uma categoria e um número. Senão, nada."""
    if len(df) < 2:
        return None
    numericas = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    if not numericas:
        return None
    y = numericas[0]
    eh_data = {c: pd.api.types.is_datetime64_any_dtype(df[c]) or
               df[c].map(lambda v: isinstance(v, (dt.date, dt.datetime))).all() for c in df.columns}
    # Datas iguais em todas as linhas (ex.: de_mes/ate_mes de um período fechado) não servem de eixo.
    datas = [c for c in df.columns if eh_data[c] and df[c].nunique() > 1]
    if datas:
        # Eixo de categorias com rótulo pronto ("mai/26"): evita mês em inglês, rótulo repetido e o
        # deslocamento de fuso que o eixo de tempo do navegador causa em datas sem hora.
        x = datas[0]
        datas_ord = pd.to_datetime(df[x])
        base = df.assign(_rotulo=[f"{MESES[d.month - 1]}/{d:%y}" for d in datas_ord], _ordem=datas_ord)
        base = base.sort_values("_ordem")
        return (alt.Chart(base).mark_line(point=True, color=COR)
                .encode(x=alt.X("_rotulo:O", title=None, sort=list(base["_rotulo"]),
                                axis=alt.Axis(labelAngle=0, labelOverlap=True)),
                        y=alt.Y(f"{y}:Q", title=y, scale=alt.Scale(zero=False)),
                        tooltip=[alt.Tooltip("_rotulo:O", title="mês"), alt.Tooltip(f"{y}:Q", format=",.2f")])
                .properties(height=280))
    texto = [c for c in df.columns if (pd.api.types.is_string_dtype(df[c]) or df[c].dtype == object)
             and not eh_data[c] and df[c].nunique() > 1]
    if texto and len(df) <= 50:
        unicas = [c for c in texto if df[c].nunique() == len(df)]
        if unicas:
            x = unicas[0]
        else:                                   # ex.: porto + estado de origem: junta num rótulo só
            x = "_rotulo"
            df = df.assign(_rotulo=df[texto].astype(str).agg(" · ".join, axis=1))
        df = df.sort_values(y, ascending=False).head(15)      # as 15 maiores; o resto fica na tabela
        return (alt.Chart(df).mark_bar(color=COR)
                .encode(y=alt.Y(f"{x}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320, labelOverlap=False)),
                        x=alt.X(f"{y}:Q", title=y, axis=alt.Axis(format="~s", tickCount=5)),
                        tooltip=[x, alt.Tooltip(f"{y}:Q", format=",.2f")])
                .properties(height=max(120, 30 * len(df))))
    return None


def mostrar_resultado(h: dict, segundos: float | None = None) -> None:
    """Resposta do agente híbrido: rota, texto, e as evidências de cada parte (tabela/SQL e trechos citados)."""
    st.caption(ROTULO_ROTA.get(h["rota"], h["rota"]))
    st.markdown(h["resposta"])
    if h.get("rag") and h["rag"]["trechos"]:
        with st.expander(f"Fontes da documentação ({len(h['rag']['trechos'])})"):
            for i, t in enumerate(h["rag"]["trechos"], 1):
                st.markdown(f"**[{i}] {t['fonte']} · {t['secao']}** (similaridade {t['similaridade']:.2f})")
                st.caption(t["texto"][:600] + ("..." if len(t["texto"]) > 600 else ""))
    r = h.get("sql")
    if not r or not r.get("linhas"):
        if segundos is not None:
            st.caption(f"{segundos:.0f} s")
        return
    df = para_df(r["colunas"], r["linhas"])
    g = grafico(df)
    if g is not None:
        st.altair_chart(g, use_container_width=True)
    with st.expander(f"Tabela ({len(df)} linhas)", expanded=g is None):
        st.dataframe(df, hide_index=True, use_container_width=True)
        st.download_button("Baixar CSV", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                           file_name="resposta.csv", mime="text/csv", key=f"csv_{id(r)}")
    with st.expander("SQL usado"):
        st.code(r["sql"], language="sql")
    rodape = f"Fonte: {', '.join(r['tabelas'])} · tabelas testadas pelo dbt"
    if segundos is not None:
        rodape += f" · {segundos:.0f} s"
    st.caption(rodape)


# ---------------------------------------------------------------- página

a = agente()

with st.sidebar:
    st.markdown("### ⛏️ Dados públicos de mineração")
    st.caption("Exportação brasileira de minério de ferro, cromita e manganês, dólar e preço internacional. "
               "Fontes públicas: Comex Stat, Banco Central, FMI, Open-Meteo e ANM.")
    if a:
        st.markdown("**Dados até**")
        for nome, mes in frescor(a).items():
            if not mes:
                st.caption(f"{nome}: sem dados")
            elif isinstance(mes, int):                      # fonte anual: só o ano
                st.caption(f"{nome}: {mes}")
            else:
                st.caption(f"{nome}: {mes:%m/%Y}")
    st.markdown("**Experimente**")
    for i, ex in enumerate(EXEMPLOS):
        if st.button(ex, key=f"ex{i}", use_container_width=True):
            st.session_state.pendente = ex
    st.divider()
    if st.button("Limpar conversa", use_container_width=True):
        st.session_state.historico = []
    st.caption("Um roteador decide se a pergunta vai para os dados (SQL), para a documentação (RAG) ou "
               "para os dois. A IA (Gemini) só escreve a consulta e o texto: os números vêm do banco, aberto só "
               "para leitura, e as explicações vêm de trechos citados. Confira sempre a tabela e as fontes.")

st.title("Pergunte aos dados")
st.caption("Pergunte em português sobre números (preço, volume, destinos, dólar) ou sobre o porquê das regras. "
           "A resposta vem com a tabela e o SQL, ou com os trechos de documentação citados.")

historico: list[dict] = st.session_state.setdefault("historico", [])
for msg in historico:
    with st.chat_message(msg["papel"], avatar="🧑" if msg["papel"] == "user" else "⛏️"):
        if msg["papel"] == "user":
            st.markdown(msg["texto"])
        elif msg.get("erro"):
            st.error(msg["erro"])
        else:
            mostrar_resultado(msg["resultado"], msg.get("segundos"))

pergunta = st.chat_input("Ex.: Quanto o Brasil exportou de manganês em 2026?", disabled=a is None)
pergunta = pergunta or st.session_state.pop("pendente", None)

if pergunta and a:
    historico.append({"papel": "user", "texto": pergunta})
    with st.chat_message("user", avatar="🧑"):
        st.markdown(pergunta)
    with st.chat_message("assistant", avatar="⛏️"):
        inicio = time.time()
        try:
            with st.spinner("Escolhendo a rota e consultando..."):
                r = a.perguntar(pergunta)
            segundos = time.time() - inicio
            mostrar_resultado(r, segundos)
            historico.append({"papel": "assistant", "resultado": r, "segundos": segundos})
            perguntar.registrar({"pergunta": pergunta, "rota": r["rota"], "resposta": r["resposta"],
                                 "sql": (r["sql"] or {}).get("sql"), "tabelas": (r["sql"] or {}).get("tabelas"),
                                 "linhas": (r["sql"] or {}).get("linhas", []),
                                 "fontes_rag": [t["fonte"] for t in (r["rag"] or {}).get("trechos", [])]}, segundos)
        except Exception as e:
            st.error(f"Não consegui responder: {e}")
            historico.append({"papel": "assistant", "erro": f"Não consegui responder: {e}"})
            perguntar.registrar({"pergunta": pergunta}, time.time() - inicio, erro=str(e))
