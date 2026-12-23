"""
Ingestão das fontes públicas para a camada bruta (schema raw) do DuckDB.

Regras de governança desta camada:
- Grava o dado como veio da fonte (texto), sem transformar. A limpeza é feita no dbt.
- Cada linha leva a origem: nome da fonte, URL consultada e data/hora da ingestão.
- Cada execução substitui a tabela inteira (idempotente): rodar duas vezes não duplica dados.
- Só leitura de APIs públicas; nenhum dado da empresa é enviado.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb
import requests

RAIZ = Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "aama_dados.duckdb"
# utf-8-sig aceita o arquivo com ou sem BOM (editores do Windows às vezes acrescentam um).
CONFIG = json.loads((RAIZ / "config" / "fontes.json").read_text(encoding="utf-8-sig"))
TIMEOUT = 60
ESPERA_MAX = 120  # segundos; teto para o tempo de espera pedido pela fonte
AGORA = datetime.now(timezone.utc)


def consultar(metodo: str, url: str, rotulo: str, tentativas: int = 4, **opcoes) -> requests.Response:
    """Consulta uma API e tenta de novo quando o problema é passageiro: limite de consultas (HTTP 429), erro do
    servidor (5xx) ou queda de conexão. Outros erros (ex.: 404) falham na hora, porque repetir não resolve."""
    for tentativa in range(1, tentativas + 1):
        ultima = tentativa == tentativas
        espera = 15 * tentativa
        try:
            resposta = requests.request(metodo, url, timeout=TIMEOUT, **opcoes)
        except (requests.ConnectionError, requests.Timeout) as erro:
            if ultima:
                raise
            motivo = type(erro).__name__
        else:
            if ultima or (resposta.status_code != 429 and resposta.status_code < 500):
                resposta.raise_for_status()
                return resposta
            motivo = f"HTTP {resposta.status_code}"
            pedida = resposta.headers.get("Retry-After", "")
            if pedida.isdigit():
                espera = min(int(pedida), ESPERA_MAX)
        print(f"      {rotulo}: {motivo}, nova tentativa em {espera}s")
        time.sleep(espera)
    raise AssertionError("tentativas precisa ser pelo menos 1")


def baixar_cambio() -> list[dict]:
    """Banco Central (SGS). A API limita consultas diárias a 10 anos por chamada; aqui o período é menor."""
    serie = CONFIG["cambio"]["serie_sgs"]
    inicio = date.fromisoformat(CONFIG["periodo_inicio"])
    url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
    params = {"formato": "json", "dataInicial": inicio.strftime("%d/%m/%Y"), "dataFinal": date.today().strftime("%d/%m/%Y")}
    resposta = consultar("GET", url, "câmbio", params=params)
    return [{"data": l["data"], "valor": l["valor"], "_url": resposta.url} for l in resposta.json()]


def ncms_dos_produtos() -> list[str]:
    """Os NCMs vêm da tabela de referência do dbt (seeds/produtos_ncm.csv): uma regra, um lugar."""
    with open(RAIZ / CONFIG["comex"]["tabela_produtos"], encoding="utf-8-sig") as arquivo:
        return [linha["ncm"] for linha in csv.DictReader(arquivo)]


def baixar_comex() -> list[dict]:
    """Comex Stat: exportações e importações por mês, NCM e país (destino ou origem).

    Atenção (descoberto em 11/11/2026): a API aplica o intervalo de MESES a cada ano, e não como período contínuo.
    "2023-01 até 2026-11" devolve só janeiro a novembro de cada ano, e os dezembros somem. Por isso a consulta
    é feita ano a ano, de janeiro a dezembro (no ano corrente, até o mês atual).
    """
    url = "https://api-comexstat.mdic.gov.br/general"
    inicio = date.fromisoformat(CONFIG["periodo_inicio"])
    hoje = date.today()
    ncms = ncms_dos_produtos()
    linhas_saida: list[dict] = []
    for fluxo in CONFIG["comex"]["fluxos"]:
        for ano in range(inicio.year, hoje.year + 1):
            mes_ini = inicio.month if ano == inicio.year else 1
            mes_fim = hoje.month if ano == hoje.year else 12
            corpo = {
                "flow": fluxo,
                "monthDetail": True,
                "period": {"from": f"{ano}-{mes_ini:02d}", "to": f"{ano}-{mes_fim:02d}"},
                "filters": [{"filter": "ncm", "values": ncms}],
                "details": ["ncm", "country"],
                "metrics": ["metricFOB", "metricKG"],
            }
            # O Comex Stat limita a frequência de consultas (HTTP 429), por isso mais tentativas que nas outras fontes.
            resposta = consultar("POST", url, f"comex {fluxo} {ano}", tentativas=6, json=corpo)
            linhas_saida += [
                {
                    "fluxo": fluxo, "ano": l["year"], "mes": l["monthNumber"], "ncm": l["coNcm"], "ncm_descricao": l["ncm"],
                    "pais": l["country"], "fob_usd": l["metricFOB"], "peso_kg": l["metricKG"],
                    "_url": url + " " + json.dumps(corpo, ensure_ascii=False),
                }
                for l in resposta.json()["data"]["list"]
            ]
            time.sleep(4)  # pausa entre consultas, para não estourar o limite da API
    return linhas_saida


def baixar_chuva() -> list[dict]:
    """NASA POWER (licença CC BY 4.0). Os últimos dias chegam com atraso, por isso o fim é 7 dias atrás.
    A NASA marca dia sem valor com um número (fill_value, hoje -999); aqui ele vira vazio, para não virar chuva negativa."""
    cfg = CONFIG["chuva"]
    url = "https://power.larc.nasa.gov/api/temporal/daily/point"
    params = {
        "parameters": "PRECTOTCORR", "community": "AG", "format": "JSON",
        "latitude": cfg["latitude"], "longitude": cfg["longitude"],
        "start": CONFIG["periodo_inicio"].replace("-", ""), "end": f"{date.today() - timedelta(days=7):%Y%m%d}",
    }
    resposta = consultar("GET", url, "chuva", params=params)
    corpo = resposta.json()
    vazio = corpo["header"]["fill_value"]
    return [
        {"data": f"{d[:4]}-{d[4:6]}-{d[6:]}", "chuva_mm": None if mm is None or mm == vazio else str(mm), "local": cfg["local"],
         "latitude": str(cfg["latitude"]), "longitude": str(cfg["longitude"]), "_url": resposta.url}
        for d, mm in corpo["properties"]["parameter"]["PRECTOTCORR"].items()
    ]


def baixar_comex_estado_porto() -> list[dict]:
    """Comex Stat: exportação por mês, NCM, estado de origem do produto e unidade da Receita Federal (porto) de saída.
    Consulta ano a ano pelo mesmo motivo de baixar_comex (a API aplica o intervalo de meses a cada ano)."""
    url = "https://api-comexstat.mdic.gov.br/general"
    inicio = date.fromisoformat(CONFIG["periodo_inicio"])
    hoje = date.today()
    ncms = ncms_dos_produtos()
    linhas_saida: list[dict] = []
    for ano in range(inicio.year, hoje.year + 1):
        mes_ini = inicio.month if ano == inicio.year else 1
        mes_fim = hoje.month if ano == hoje.year else 12
        corpo = {
            "flow": "export",
            "monthDetail": True,
            "period": {"from": f"{ano}-{mes_ini:02d}", "to": f"{ano}-{mes_fim:02d}"},
            "filters": [{"filter": "ncm", "values": ncms}],
            "details": ["ncm", "state", "urf"],
            "metrics": ["metricFOB", "metricKG"],
        }
        resposta = consultar("POST", url, f"comex estado/porto {ano}", tentativas=6, json=corpo)
        linhas_saida += [
            {
                "ano": l["year"], "mes": l["monthNumber"], "ncm": l["coNcm"], "uf": l["state"], "urf": l["urf"],
                "fob_usd": l["metricFOB"], "peso_kg": l["metricKG"],
                "_url": url + " " + json.dumps(corpo, ensure_ascii=False),
            }
            for l in resposta.json()["data"]["list"]
        ]
        time.sleep(4)
    return linhas_saida


def baixar_ferro_internacional() -> list[dict]:
    """Preço global do minério de ferro do FMI, republicado pelo FRED (St. Louis Fed) em CSV público, sem chave."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv"
    params = {"id": CONFIG["ferro_internacional"]["serie_fred"], "cosd": CONFIG["periodo_inicio"]}
    resposta = consultar("GET", url, "ferro internacional", params=params)
    linhas = list(csv.DictReader(resposta.text.splitlines()))
    serie = CONFIG["ferro_internacional"]["serie_fred"]
    return [{"data": l["observation_date"], "valor": l[serie], "_url": resposta.url} for l in linhas]


FONTES = {
    "cambio_usd": ("Banco Central do Brasil - SGS", baixar_cambio),
    "comex_minerios": ("Comex Stat - MDIC", baixar_comex),
    "comex_estado_porto": ("Comex Stat - MDIC", baixar_comex_estado_porto),
    "chuva_diaria": ("NASA POWER", baixar_chuva),
    "ferro_internacional": ("FMI via FRED (St. Louis Fed)", baixar_ferro_internacional),
}


def gravar(con: duckdb.DuckDBPyConnection, tabela: str, fonte: str, linhas: list[dict]) -> None:
    if not linhas:
        raise RuntimeError(f"{tabela}: a fonte não retornou linhas")
    colunas = [c for c in linhas[0] if c != "_url"]
    definicao = ", ".join(f'"{c}" VARCHAR' for c in colunas)
    con.execute(f"CREATE OR REPLACE TABLE raw.{tabela} ({definicao}, _fonte VARCHAR, _url VARCHAR, _ingerido_em TIMESTAMPTZ)")
    valores = [[l[c] for c in colunas] + [fonte, l["_url"], AGORA] for l in linhas]
    marcadores = ", ".join("?" for _ in range(len(colunas) + 3))
    con.executemany(f"INSERT INTO raw.{tabela} VALUES ({marcadores})", valores)


def gravar_arquivo_local(con: duckdb.DuckDBPyConnection, tabela: str, cfg: dict) -> int:
    """Fontes baixadas à mão (o site da ANM bloqueia programas): lê os CSVs da pasta configurada.

    Mesmas regras da camada bruta: texto como veio, origem em cada linha, tabela substituída inteira.
    Só as colunas listadas em config/fontes.json entram (a CFEM traz CPF de pessoa física, que fica de fora).
    A data do arquivo vai em _arquivo_modificado_em, para o dbt avisar quando o arquivo estiver velho.
    """
    pasta = RAIZ / CONFIG["anm"]["pasta"]
    arquivos = sorted(pasta.glob(cfg["padrao"]))
    if not arquivos:
        raise RuntimeError(f"nenhum arquivo {cfg['padrao']} em {pasta}. Baixe pelo navegador em {cfg['url']} "
                           "(o site bloqueia programas). Os dados anteriores foram mantidos.")
    modificado = datetime.fromtimestamp(max(a.stat().st_mtime for a in arquivos), timezone.utc)
    lista = ", ".join("'" + str(a).replace("\\", "/").replace("'", "''") + "'" for a in arquivos)
    colunas = ", ".join(f'"{origem}" AS {nome}' for nome, origem in cfg["colunas"].items())
    origem = f"{cfg['url']} (arquivo local: {', '.join(a.name for a in arquivos)})"
    con.execute(f"""
        CREATE OR REPLACE TABLE raw.{tabela} AS
        SELECT {colunas},
               'Agência Nacional de Mineração - dados abertos' AS _fonte,
               ?::VARCHAR AS _url,
               ?::TIMESTAMPTZ AS _arquivo_modificado_em,
               ?::TIMESTAMPTZ AS _ingerido_em
        FROM read_csv([{lista}], encoding = 'latin-1', all_varchar = true, union_by_name = true)""",
        [origem, modificado, AGORA])
    return con.execute(f"SELECT count(*) FROM raw.{tabela}").fetchone()[0]


def main() -> int:
    BANCO.parent.mkdir(exist_ok=True)
    con = duckdb.connect(str(BANCO))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    # Tabela antiga do estudo com manganês (produto errado, corrigido em 11/11/2026): substituída por raw.comex_minerios.
    con.execute("DROP TABLE IF EXISTS raw.comex_manganes")
    con.execute("""CREATE TABLE IF NOT EXISTS raw._log_ingestao (
        tabela VARCHAR, fonte VARCHAR, linhas INTEGER, status VARCHAR, erro VARCHAR, executado_em TIMESTAMPTZ)""")

    falhas = 0
    for tabela, (fonte, baixar) in FONTES.items():
        try:
            linhas = baixar()
            gravar(con, tabela, fonte, linhas)
            con.execute("INSERT INTO raw._log_ingestao VALUES (?, ?, ?, 'ok', NULL, ?)", [tabela, fonte, len(linhas), AGORA])
            print(f"ok    raw.{tabela:<16} {len(linhas):>6} linhas  ({fonte})")
        except Exception as erro:  # registra e segue com as outras fontes
            falhas += 1
            con.execute("INSERT INTO raw._log_ingestao VALUES (?, ?, 0, 'erro', ?, ?)", [tabela, fonte, str(erro)[:500], AGORA])
            print(f"ERRO  raw.{tabela:<16} {erro}")

    fonte = "Agência Nacional de Mineração - dados abertos (arquivo baixado à mão)"
    for tabela, cfg in CONFIG["anm"]["arquivos"].items():
        try:
            n = gravar_arquivo_local(con, tabela, cfg)
            con.execute("INSERT INTO raw._log_ingestao VALUES (?, ?, ?, 'ok', NULL, ?)", [tabela, fonte, n, AGORA])
            print(f"ok    raw.{tabela:<16} {n:>6} linhas  (ANM, arquivo local)")
        except Exception as erro:
            falhas += 1
            con.execute("INSERT INTO raw._log_ingestao VALUES (?, ?, 0, 'erro', ?, ?)", [tabela, fonte, str(erro)[:500], AGORA])
            print(f"ERRO  raw.{tabela:<16} {erro}")
    con.close()
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
