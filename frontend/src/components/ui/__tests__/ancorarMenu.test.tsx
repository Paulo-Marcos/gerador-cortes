import { readFileSync } from 'node:fs';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ancorarMenu, posicaoDoMenu } from '../ancorarMenu';

// O "⋯" da última linha de Shorts abria DENTRO do painel da live, que recorta: era preciso rolar
// para ver os itens. Ele passa a abrir na camada do topo do navegador, sempre dentro da janela.

const JANELA = { largura: 1000, altura: 600 };
const PAINEL = { largura: 220, altura: 120 };
const gatilho = (left: number, top: number) => ({ left, right: left + 32, top, bottom: top + 32 });

describe('posicaoDoMenu', () => {
  it('com espaço, abre logo abaixo, alinhado à direita ou à esquerda do gatilho', () => {
    expect(posicaoDoMenu(gatilho(500, 100), PAINEL, JANELA, 'right')).toEqual({ topo: 136, esquerda: 312 });
    expect(posicaoDoMenu(gatilho(500, 100), PAINEL, JANELA, 'left')).toEqual({ topo: 136, esquerda: 500 });
  });

  it('na última linha da janela, abre para cima, inteiro', () => {
    expect(posicaoDoMenu(gatilho(500, 550), PAINEL, JANELA, 'right').topo).toBe(550 - 4 - 120);
  });

  it('sem espaço nem abaixo nem acima, encosta na borda e continua na janela', () => {
    expect(posicaoDoMenu(gatilho(500, 60), PAINEL, { largura: 1000, altura: 180 }, 'right').topo).toBe(180 - 8 - 120);
  });

  it('nunca sai pelos lados', () => {
    expect(posicaoDoMenu(gatilho(10, 100), PAINEL, JANELA, 'right').esquerda).toBe(8);
    expect(posicaoDoMenu(gatilho(960, 100), PAINEL, JANELA, 'left').esquerda).toBe(1000 - 8 - 220);
  });
});

describe('ancorarMenu', () => {
  afterEach(() => vi.unstubAllGlobals());

  function cena(topoDoGatilho: number) {
    const ouvintes = new Map<string, () => void>();
    vi.stubGlobal('window', {
      innerWidth: JANELA.largura,
      innerHeight: JANELA.altura,
      addEventListener: (tipo: string, fn: () => void) => ouvintes.set(tipo, fn),
      removeEventListener: (tipo: string) => ouvintes.delete(tipo),
    });
    const estado = { topo: topoDoGatilho };
    const painel = { showPopover: vi.fn(), offsetWidth: 220, offsetHeight: 120, style: {} as Record<string, string> };
    const dono = { getBoundingClientRect: () => gatilho(500, estado.topo) };
    const parar = ancorarMenu(dono as never, painel as never, 'right');
    return { ouvintes, estado, painel, parar };
  }

  it('sobe para a camada do topo e fica preso à janela, junto do gatilho', () => {
    const { painel } = cena(100);
    expect(painel.showPopover).toHaveBeenCalledOnce();
    expect(painel.style).toMatchObject({ position: 'fixed', top: '136px', left: '312px' });
  });

  it('acompanha o gatilho na rolagem e para de ouvir ao fechar', () => {
    const { ouvintes, estado, painel, parar } = cena(100);
    estado.topo = 200;
    ouvintes.get('scroll')!();
    expect(painel.style.top).toBe('236px');
    expect([...ouvintes.keys()]).toEqual(['scroll', 'resize']);
    parar!();
    expect(ouvintes.size).toBe(0);
  });

  it('navegador sem popover: não quebra, fica o `absolute` da classe', () => {
    expect(ancorarMenu({} as never, { style: {} } as never, 'right')).toBeUndefined();
  });

  it('o OverflowMenu ancora o painel ao abrir', () => {
    const fonte = readFileSync('src/components/ui/overflow-menu.tsx', 'utf8');
    expect(fonte).toContain('return ancorarMenu(wrapRef.current, painelRef.current, align);');
    expect(fonte).toMatch(/ref=\{painelRef\}\s+popover="manual"\s+role="menu"/);
  });
});
