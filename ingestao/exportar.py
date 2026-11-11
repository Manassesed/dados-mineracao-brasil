"""
Exporta as tabelas prontas (schema marts) para a pasta "exportar", para abrir no Power BI Desktop sem instalar driver.

- Parquet: formato recomendado; guarda os tipos (data, número) e o Power BI lê direto (Obter dados > Parquet).
- CSV: separador "," e ponto decimal (padrão internacional). No Power BI em português, escolha
  a localidade "Inglês (Estados Unidos)" ao importar, ou prefira o Parquet, que não tem esse problema.
"""
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "aama_dados.duckdb"
DESTINO = RAIZ / "exportar"


def main() -> None:
    DESTINO.mkdir(exist_ok=True)
    con = duckdb.connect(str(BANCO), read_only=True)
    tabelas = [linha[0] for linha in con.execute(
        "select table_name from information_schema.tables where table_schema = 'marts' order by 1").fetchall()]
    for tabela in tabelas:
        parquet = (DESTINO / f"{tabela}.parquet").as_posix()
        csv = (DESTINO / f"{tabela}.csv").as_posix()
        con.execute(f"COPY marts.{tabela} TO '{parquet}' (FORMAT parquet)")
        con.execute(f"COPY marts.{tabela} TO '{csv}' (FORMAT csv, HEADER)")
        linhas = con.execute(f"select count(*) from marts.{tabela}").fetchone()[0]
        print(f"ok    exportar/{tabela}  ({linhas} linhas, .parquet e .csv)")
    con.close()


if __name__ == "__main__":
    main()
