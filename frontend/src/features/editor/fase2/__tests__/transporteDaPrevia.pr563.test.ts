import { Children, createElement, isValidElement, useState, type ReactElement, type ReactNode } from 'react';
import type { PlayerRef } from '@remotion/player';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { alternarModoFoco } from '@/upgrade/modoFoco';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';
import { TransporteDaPrevia } from '../TransporteDaPrevia';

// Issue 563: os controles do player AGEM. Que eles existem na tela, o linhaSempreAVista confere;
// aqui cada um é acionado, contra um player de mentira que avisa as mudanças como o do Remotion.

type Props = Record<string, unknown> & { children?: ReactNode };

function playerDeMentira() {
  const ouvintes = new Map<string, Set<() => void>>();
  const estado = { tocando: false, volume: 1, mudo: false };
  const avisar = (evento: string) => ouvintes.get(evento)?.forEach((o) => o());
  const mudarMudo = (mudo: boolean) => () => {
    estado.mudo = mudo;
    avisar('mutechange');
  };
  return {
    estado,
    avisar,
    quantosOuvem: () => [...ouvintes.values()].reduce((n, s) => n + s.size, 0),
    addEventListener: (evento: string, o: () => void) => ouvintes.set(evento, (ouvintes.get(evento) ?? new Set()).add(o)),
    removeEventListener: (evento: string, o: () => void) => ouvintes.get(evento)?.delete(o),
    isPlaying: () => estado.tocando,
    getVolume: () => estado.volume,
    isMuted: () => estado.mudo,
    toggle: vi.fn(() => {
      estado.tocando = !estado.tocando;
      avisar(estado.tocando ? 'play' : 'pause');
    }),
    mute: vi.fn(mudarMudo(true)),
    unmute: vi.fn(mudarMudo(false)),
    setVolume: vi.fn((volume: number) => {
      estado.volume = volume;
      avisar('volumechange');
    }),
    requestFullscreen: vi.fn(),
  };
}

/** Os elementos da barra. Botão que recebe `rotulo` ou `tela` é componente sem hook: abre até o <button>. */
function elementos(no: ReactNode): ReactElement<Props>[] {
  return Children.toArray(no).flatMap((filho) => {
    if (!isValidElement<Props>(filho)) return [];
    if (typeof filho.type === 'function' && ('rotulo' in filho.props || 'tela' in filho.props)) {
      return elementos((filho.type as (p: Props) => ReactNode)(filho.props));
    }
    return [filho, ...elementos(filho.props.children)];
  });
}

let player = playerDeMentira();
const playerRef = { current: null as PlayerRef | null };
const alternarVelocidade = vi.fn();
const irPara = vi.fn();
let barra: ReactNode = null;
let trocarPlayer: (chave: string) => void = () => undefined;
let limpar: () => Promise<void> = async () => undefined;

const ligar = (novo: ReturnType<typeof playerDeMentira>) => {
  player = novo;
  playerRef.current = novo as unknown as PlayerRef;
};

/** Roda os efeitos da barra de verdade; o desenho fica em `barra`, porque o domMinimo não desenha. */
async function abrir(temCenas = true) {
  const relogio = criarRelogioDoPlayer(12);
  const Sonda = () => {
    const [playerKey, setPlayerKey] = useState('a');
    trocarPlayer = setPlayerKey;
    barra = TransporteDaPrevia({
      playerRef,
      playerKey,
      relogio,
      duracaoSeg: 60,
      velocidade: { taxa: 1.5, alternar: alternarVelocidade },
      navegacao: { temCenas, irPara },
    });
    return null;
  };
  ({ limpar } = montar(createElement(Sonda)));
  await assentar();
}

const controle = (rotulo: string) => {
  const achado = elementos(barra).find((e) => String(e.props['aria-label'] ?? '').startsWith(rotulo));
  if (!achado) throw new Error(`sem o controle "${rotulo}"`);
  return achado.props;
};
const clicar = async (rotulo: string) => {
  (controle(rotulo).onClick as () => void)();
  await assentar();
};

beforeEach(() => {
  vi.clearAllMocks();
  ligar(playerDeMentira());
});
afterEach(() => limpar());

describe('cada controle age no player', () => {
  it('tocar e pausar, e o botão diz o que o próximo clique faz', async () => {
    await abrir();
    await clicar('Tocar');
    expect(player.toggle).toHaveBeenCalledTimes(1);
    await clicar('Pausar');
    expect(player.toggle).toHaveBeenCalledTimes(2);
    expect(controle('Tocar')).toBeTruthy();
  });

  it('o rótulo segue o player quando quem toca é o teclado ou o vídeo acaba', async () => {
    await abrir();
    player.estado.tocando = true;
    player.avisar('play');
    await assentar();
    expect(controle('Pausar')).toBeTruthy();
    player.estado.tocando = false;
    player.avisar('ended');
    await assentar();
    expect(controle('Tocar')).toBeTruthy();
  });

  it('cena anterior e próxima cena; sem cenas, ficam desligadas', async () => {
    await abrir();
    await clicar('Cena anterior');
    expect(irPara).toHaveBeenLastCalledWith('anterior');
    await clicar('Próxima cena');
    expect(irPara).toHaveBeenLastCalledWith('proxima');
    expect(controle('Próxima cena').disabled).toBe(false);
    await limpar();
    await abrir(false);
    expect(controle('Cena anterior').disabled).toBe(true);
    expect(controle('Próxima cena').disabled).toBe(true);
  });

  it('tirar e ligar o som; mudo, a barra de volume mostra zero', async () => {
    await abrir();
    await clicar('Tirar o som');
    expect(player.mute).toHaveBeenCalled();
    expect(controle('Volume').value).toBe(0);
    await clicar('Ligar o som');
    expect(player.unmute).toHaveBeenCalledTimes(1);
    expect(controle('Volume').value).toBe(1);
  });

  it('mexer no volume também tira do mudo, e soltar o mouse devolve as teclas', async () => {
    await abrir();
    await clicar('Tirar o som');
    (controle('Volume').onChange as (e: unknown) => void)({ target: { value: '0.4' } });
    await assentar();
    expect(player.setVolume).toHaveBeenCalledWith(0.4);
    expect(player.estado.mudo).toBe(false);
    expect(controle('Volume').value).toBe(0.4);
    const blur = vi.fn();
    (controle('Volume').onPointerUp as (e: unknown) => void)({ currentTarget: { blur } });
    expect(blur).toHaveBeenCalledTimes(1);
  });

  it('velocidade, só o vídeo em tela cheia e modo foco', async () => {
    await abrir();
    await clicar('Velocidade 1,5x');
    expect(alternarVelocidade).toHaveBeenCalledTimes(1);
    await clicar('Só o vídeo em tela cheia');
    expect(player.requestFullscreen).toHaveBeenCalledTimes(1);
    expect(controle('Modo foco').onClick).toBe(alternarModoFoco);
  });
});

describe('quando o Player remonta', () => {
  it('o novo nasce com som: o mudo escolhido volta, e a barra passa a ouvir o novo', async () => {
    await abrir();
    await clicar('Tirar o som');
    const antigo = player;
    ligar(playerDeMentira());
    trocarPlayer('b');
    await assentar();
    expect(player.mute).toHaveBeenCalled();
    expect(antigo.quantosOuvem()).toBe(0);
    await clicar('Tocar');
    expect(controle('Pausar')).toBeTruthy();
  });

  it('com som, continua com som', async () => {
    await abrir();
    ligar(playerDeMentira());
    trocarPlayer('b');
    await assentar();
    expect(player.mute).not.toHaveBeenCalled();
  });
});
