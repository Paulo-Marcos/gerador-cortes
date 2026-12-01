import { afterEach, describe, expect, it } from 'vitest';
import { assentar, montar } from '../../__tests__/domMinimo';
import { useVistaDaOnda } from '../useFaixaDeQuadros';
import type { VistaDaOnda } from '../posicoesDaFaixa';

// D-1159: a filmstrip segue a onda. Quem rola e dá zoom é o wavesurfer; o hook escuta
// os eventos dele e devolve a vista. Se ele parasse de escutar a rolagem, a faixa
// ficaria parada enquanto a onda anda: o quadro sairia de baixo do som.

type Ouvinte = () => void;

function ondaFalsa() {
  const ouvintes = new Map<string, Set<Ouvinte>>();
  const estado = { rolagem: 0, larguraVisivel: 600, larguraTotal: 2400, duracao: 120 };
  const onda = {
    getScroll: () => estado.rolagem,
    getWidth: () => estado.larguraVisivel,
    getWrapper: () => ({ scrollWidth: estado.larguraTotal }) as HTMLElement,
    getDuration: () => estado.duracao,
    on: (evento: string, ouvinte: Ouvinte) => {
      const daVez = ouvintes.get(evento) ?? new Set<Ouvinte>();
      daVez.add(ouvinte);
      ouvintes.set(evento, daVez);
      return () => daVez.delete(ouvinte);
    },
  };
  const emitir = (evento: string) => ouvintes.get(evento)?.forEach((ouvinte) => ouvinte());
  const escutando = () => [...ouvintes.values()].reduce((total, daVez) => total + daVez.size, 0);
  return { onda, estado, emitir, escutando };
}

let vistas: (VistaDaOnda | null)[] = [];
let limpar: (() => Promise<void>) | null = null;

function Sonda({ onda, pronta }: { onda: ReturnType<typeof ondaFalsa>['onda']; pronta: boolean }) {
  vistas.push(useVistaDaOnda({ current: onda as never }, pronta));
  return null;
}

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vistas = [];
});

describe('useVistaDaOnda', () => {
  it('antes da onda ficar pronta não há vista', async () => {
    const { onda, escutando } = ondaFalsa();
    limpar = montar(<Sonda onda={onda} pronta={false} />).limpar;
    await assentar();

    expect(vistas.at(-1)).toBeNull();
    expect(escutando()).toBe(0);
  });

  it('pronta, lê a vista da onda', async () => {
    const { onda } = ondaFalsa();
    limpar = montar(<Sonda onda={onda} pronta />).limpar;
    await assentar();

    expect(vistas.at(-1)).toEqual({ rolagem: 0, larguraVisivel: 600, larguraTotal: 2400, duracao: 120 });
  });

  it.each([
    ['a rolagem', 'scroll', { rolagem: 800 }],
    ['o zoom', 'zoom', { larguraTotal: 4800 }],
    ['o redesenho', 'redrawcomplete', { larguraVisivel: 900 }],
  ])('acompanha %s da onda', async (_nome, evento, mudanca) => {
    const { onda, estado, emitir } = ondaFalsa();
    limpar = montar(<Sonda onda={onda} pronta />).limpar;
    await assentar();

    Object.assign(estado, mudanca);
    emitir(evento);
    await assentar();

    expect(vistas.at(-1)).toMatchObject(mudanca);
  });

  it('vista igual não redesenha a faixa', async () => {
    const { onda, emitir } = ondaFalsa();
    limpar = montar(<Sonda onda={onda} pronta />).limpar;
    await assentar();
    const desenhos = vistas.length;

    emitir('scroll');
    await assentar();

    expect(vistas.length).toBe(desenhos);
  });

  it('ao sair, para de escutar a onda', async () => {
    const { onda, escutando } = ondaFalsa();
    const tela = montar(<Sonda onda={onda} pronta />);
    await assentar();
    expect(escutando()).toBe(3);

    tela.desmontar();
    await assentar();

    expect(escutando()).toBe(0);
    limpar = tela.limpar;
  });
});
