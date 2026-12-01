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
    "O Brasil vende minério de ferro com desconto em relação ao preço internacional? Como evoluiu no último ano?",
    "Quanto a pelota vale a mais que os finos por tonelada no último mês?",
    "Para quais países o Brasil exportou cromita nos últimos 12 meses?",
    "Como o preço do manganês exportado variou mês a mês em 2026?",
    "Por quais portos sai o minério de ferro exportado?",
    "O preço do minério de ferro acompanha o dólar?",
]

COR = "#B4532A"   # óxido de ferro
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


# ---------------------------------------------------------------- estado

def agente() -> perguntar.Agente | None:
    if "agente" not in st.session_state:
        try:
            a = perguntar.Agente()
            a.chave = perguntar.carregar_chave()
            st.session_state.agente = a
        except SystemExit as e:          # chave ou banco ausentes
            st.error(str(e))
            return None
    return st.session_state.agente


def frescor(a: perguntar.Agente) -> dict:
    if "frescor" not in st.session_state:
        con = a.con
        st.session_state.frescor = {
            "Comércio (Comex Stat)": con.execute(
                "select max(mes) from marts.mart_indicadores_mensais where comercio_publicado").fetchone()[0],
            "Preço internacional (FMI)": con.execute(
                "select max(mes) from marts.mart_ferro_brasil_vs_mundo").fetchone()[0],
            "Dólar (Banco Central)": con.execute(
                "select max(mes) from marts.mart_indicadores_mensais where brl_por_usd_medio is not null").fetchone()[0],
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


def mostrar_resultado(r: dict, segundos: float | None = None) -> None:
    st.markdown(r["resposta"])
    if not r.get("linhas"):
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
               "Fontes públicas: Comex Stat, Banco Central, FMI e Open-Meteo.")
    if a:
        st.markdown("**Dados até**")
        for nome, mes in frescor(a).items():
            st.caption(f"{nome}: {mes:%m/%Y}" if mes else f"{nome}: sem dados")
    st.markdown("**Experimente**")
    for i, ex in enumerate(EXEMPLOS):
        if st.button(ex, key=f"ex{i}", use_container_width=True):
            st.session_state.pendente = ex
    st.divider()
    if st.button("Limpar conversa", use_container_width=True):
        st.session_state.historico = []
    st.caption("A IA (Gemini) só escreve a consulta e o texto. Os números vêm do banco, "
               "aberto só para leitura. Confira sempre a tabela e o SQL.")

st.title("Pergunte aos dados")
st.caption("Pergunte em português. A resposta vem com a tabela que a sustenta e o SQL usado.")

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
            with st.spinner("Consultando os dados..."):
                r = a.perguntar(pergunta)
            segundos = time.time() - inicio
            mostrar_resultado(r, segundos)
            historico.append({"papel": "assistant", "resultado": r, "segundos": segundos})
            perguntar.registrar(r, segundos)
        except Exception as e:
            st.error(f"Não consegui responder: {e}")
            historico.append({"papel": "assistant", "erro": f"Não consegui responder: {e}"})
            perguntar.registrar({"pergunta": pergunta}, time.time() - inicio, erro=str(e))
