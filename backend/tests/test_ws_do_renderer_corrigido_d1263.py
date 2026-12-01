"""O `ws` do renderer fica na versão que fecha o GHSA-37g9-w4hg-h9qr (D-1263).

O `@remotion/renderer` 4.0.535 fixa o `ws` em 8.21.0, exposto a um DoS por
falta de memória (pongs automáticos sem limite; alto, corrigido na 8.23.0).
O `npm audit fix` não resolve, porque a versão é exata: quem segura a
correção é o `overrides` do `video-renderer/package.json`. Uma atualização do
Remotion ou um lock regenerado sem o override voltaria à cópia exposta; este
teste pega isso antes do `npm audit` do CI.
"""

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PRIMEIRA_CORRIGIDA = (8, 23, 0)


def _versao(texto: str) -> tuple[int, ...]:
    return tuple(int(parte) for parte in texto.split("-", 1)[0].split("."))


def test_toda_copia_do_ws_no_lock_do_renderer_esta_corrigida():
    lock = json.loads((RAIZ / "video-renderer/package-lock.json").read_text(encoding="utf-8"))
    copias = {
        caminho: dados["version"]
        for caminho, dados in lock["packages"].items()
        if caminho == "node_modules/ws" or caminho.endswith("/node_modules/ws")
    }
    assert copias, "o renderer deixou de usar o ws: reveja o override da D-1263"
    expostas = {c: v for c, v in copias.items() if _versao(v) < PRIMEIRA_CORRIGIDA}
    assert not expostas, f"ws abaixo de 8.23.0 (GHSA-37g9-w4hg-h9qr): {expostas}"


def test_o_override_segura_o_ws_que_o_remotion_fixa():
    manifesto = json.loads((RAIZ / "video-renderer/package.json").read_text(encoding="utf-8"))
    override = manifesto.get("overrides", {}).get("ws")
    assert override is not None, "sem o override, o npm volta ao ws 8.21.0 do Remotion"
    assert _versao(override) >= PRIMEIRA_CORRIGIDA
