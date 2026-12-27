"""O primeiro quadro de um trecho da grade com palco (RN-83)."""

# O mesmo filtro da imagem do short (`ffmpeg_short._DO_ZERO`).
_DO_ZERO = "fps=30:start_time=0"


def comecar_a_imagem_no_zero(filtro: str) -> str:
    """O filtro do trecho com a imagem da live desde o primeiro quadro.

    O `-ss` quase nunca cai em cima de um quadro da live, e o primeiro que sobra chega uma
    fração depois. O palco começa no zero: sem isto, o trecho abre com um quadro de janela
    preta. O palco já sai a 30 quadros por segundo, e a imagem vai para a mesma taxa antes
    dos recortes.

    Exemplo:
        >>> comecar_a_imagem_no_zero("[1:v]setsar=1[bg0]; [0:v]scale=1920:1080[srcTela]")
        '[1:v]setsar=1[bg0]; [0:v]fps=30:start_time=0,scale=1920:1080[srcTela]'
    """
    return filtro.replace("[0:v]", f"[0:v]{_DO_ZERO},", 1)
