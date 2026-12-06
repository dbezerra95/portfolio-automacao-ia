import argparse
import os
import re
from contextlib import nullcontext
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

from rpa_legacy.reconcile import make_report
from rpa_legacy.robot import collect
from rpa_legacy.server import local_legacy_server


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Concilia contribuições fictícias")
    parser.add_argument("--competencia", required=True)
    parser.add_argument("--url", help="URL do sistema legado; sem esta opção inicia o demonstrador local")
    parser.add_argument("--folha", type=Path, default=Path("data/folha.xlsx"))
    parser.add_argument("--saida", type=Path, default=Path("output"))
    args = parser.parse_args()
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", args.competencia):
        parser.error("competência deve ter formato AAAA-MM")
    username, password = os.getenv("LEGACY_USER"), os.getenv("LEGACY_PASSWORD")
    if not username or not password:
        parser.error("configure LEGACY_USER e LEGACY_PASSWORD no ambiente ou em .env")
    with local_legacy_server() if not args.url else nullcontext(args.url) as url:
        export = collect(url, username, password, args.competencia, args.saida)
        counts = make_report(export, args.folha, args.competencia, Decimal(os.getenv("RPA_TOLERANCE", "0.01")), args.saida / "conciliacao.xlsx")
        print("Resumo:", ", ".join(f"{k}: {v}" for k, v in counts.items()) or "nenhum registro")
        print(f"Relatório: {args.saida / 'conciliacao.xlsx'}")


if __name__ == "__main__":
    main()
