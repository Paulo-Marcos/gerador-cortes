"""As falhas de abrir o Chrome do robô, antes de existir página.

Saíram de `navegador_assistido` para quem só precisa reconhecê-las (a classificação do
erro e a nova tentativa, RN-55) não carregar o navegador inteiro.
"""

from __future__ import annotations


class NavegadorIndisponivel(RuntimeError):
    """Nao deu para colocar um Chrome de depuracao no ar para este perfil.

    Excecao PROPRIA, e nao a do roteiro do TikTok: esta camada nao sabe em que
    passo de que plataforma ela foi chamada. Quem sabe e o roteiro, e e ele que
    traduz isto para "falhou ao abrir" com a orientacao certa.
    """


class ChromeNaoAbriu(NavegadorIndisponivel):
    """O Chrome do perfil nao abriu — o unico caso que o robo traduz para ABRIR.

    Subclasse, e nao uma excecao nova, porque continua sendo "navegador
    indisponivel". Existe para separar esta falha da porta ocupada, que o robo
    nunca traduziu e continua subindo como veio (D-718).
    """


class ConexaoRecusada(RuntimeError):
    """O Chrome abriu, mas não aceitou a conexão do robô.

    Não herda de `NavegadorIndisponivel`: o robô do Studio e o das capas tratam aquela
    como "não há navegador" e desistem calados; esta eles já deixavam subir como erro.
    """


class PlaywrightAusente(RuntimeError):
    """O Playwright nao esta instalado: dependencia opcional, so os robos param."""


# As que só acontecem antes de haver aba: nada foi enviado, e tentar de novo é seguro.
# O `PlaywrightAusente` também é de antes, mas a segunda tentativa daria no mesmo.
FALHAS_AO_ABRIR = (NavegadorIndisponivel, ConexaoRecusada)
