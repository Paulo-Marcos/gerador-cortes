"""O PyYAML do Lock Check acompanha o do backend (D-1253, D-1252).

O `pip install` do `lock-check.yml` fixa a versão, mas o Dependabot de pip não
lê o `run:` de um workflow: depois de um bump no `requirements.txt` as duas se
afastariam caladas, e o juiz rodaria com uma versão que o resto não testa.
"""

from __future__ import annotations

import re

from tests.test_lock_check_merge_base_d1220 import RAIZ, WORKFLOW


def _versao_no_requirements() -> str:
    texto = (RAIZ / "backend" / "requirements.txt").read_text(encoding="utf-8")
    return re.findall(r"^pyyaml==(\S+)", texto, flags=re.MULTILINE | re.IGNORECASE)[0]


def test_o_pyyaml_do_lock_check_e_o_mesmo_do_backend():
    versoes = re.findall(
        r"pip install .*\bpyyaml==(\S+)", WORKFLOW.read_text(encoding="utf-8"), flags=re.IGNORECASE
    )

    assert versoes
    assert set(versoes) == {_versao_no_requirements()}
