"""Relatório de tamanho dos perfis do navegador do robô, e a faxina do cache (D-1299).

Uso, de dentro de `backend/` e pelo `.venv`:

    python dev-utils/perfis_do_navegador.py                  # só mede
    python dev-utils/perfis_do_navegador.py --limpar         # mede, limpa, mede
    python dev-utils/perfis_do_navegador.py --detalhar Default/IndexedDB
    python dev-utils/perfis_do_navegador.py --instancia C:/PRD/gerador-cortes/instance

Só o cache sai (ver `domain/publicacao/cache_do_perfil.py`), e só de perfil
com o navegador fechado: o aberto aparece como `aberto` e fica como está.
"""

import argparse
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.domain.publicacao.cache_do_perfil import tamanho_legivel
from app.services import cache_dos_perfis


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--instancia", type=Path, help="a pasta instance/ (padrão: a deste repo)")
    parser.add_argument("--limpar", action="store_true", help="apaga o cache dos perfis fechados")
    parser.add_argument("--detalhar", metavar="SUBPASTA", help="ex.: Default/IndexedDB")
    args = parser.parse_args()

    resultados = cache_dos_perfis.limpar_perfis_fechados(args.instancia, simular=not args.limpar)
    if not resultados:
        print("Nenhum perfil em channels/*/browser/.")
        return
    print(cache_dos_perfis.relatorio(resultados))
    if args.detalhar:
        for perfil in cache_dos_perfis.perfis_da_instancia(args.instancia):
            print(f"\n{perfil.parent.parent.name}/{perfil.name}/{args.detalhar}")
            for nome, tamanho in cache_dos_perfis.subpastas_por_tamanho(perfil / args.detalhar)[
                :10
            ]:
                print(f"    {nome:<60} {tamanho_legivel(tamanho):>10}")


if __name__ == "__main__":
    main()
