import { readFileSync } from 'node:fs';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '../../__tests__/domMinimo';
import { useEscFecha } from '@/hooks/useEscFecha';

// "Ferramentas avançadas" do editor só fechava com clique fora: o Esc não fazia nada.

type Ouvinte = (e: unknown) => void;
const global = globalThis as unknown as Record<string, unknown>;
let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function abrir(aberto: boolean) {
  const fechar = vi.fn();
  const focus = vi.fn();
  const naCaptura = new Set<Ouvinte>();
  const gatilho = { current: { focus } as unknown as HTMLElement };
  function Painel() {
    useEscFecha(aberto, fechar, gatilho);
    return null;
  }
  ({ limpar } = montar(<Painel />));
  Object.assign(global.document as object, {
    addEventListener: (_t: string, f: Ouvinte, captura?: boolean) => captura && naCaptura.add(f),
    removeEventListener: (_t: string, f: Ouvinte) => naCaptura.delete(f),
  });
  await assentar();
  const apertar = (key: string) => {
    const e = { key, stopPropagation: vi.fn() };
    naCaptura.forEach((f) => f(e));
    return e;
  };
  return { fechar, focus, apertar };
}

describe('Esc fecha o painel aberto', () => {
  it('fecha, devolve o foco ao botão e não deixa o Esc seguir para o que está atrás', async () => {
    const painel = await abrir(true);
    const e = painel.apertar('Escape');
    expect(painel.fechar).toHaveBeenCalledOnce();
    expect(painel.focus).toHaveBeenCalledOnce();
    expect(e.stopPropagation).toHaveBeenCalledOnce();
  });

  it('outra tecla passa, e fechado ele não escuta nada', async () => {
    const aberto = await abrir(true);
    const e = aberto.apertar('a');
    expect(aberto.fechar).not.toHaveBeenCalled();
    expect(e.stopPropagation).not.toHaveBeenCalled();
    await limpar();
    const fechado = await abrir(false);
    fechado.apertar('Escape');
    expect(fechado.fechar).not.toHaveBeenCalled();
  });

  it('as Ferramentas avançadas do editor usam o Esc', () => {
    const fonte = readFileSync('src/features/editor/fase1/TimelinePanel.tsx', 'utf8');
    const menu = fonte.slice(fonte.indexOf('function AdvancedMenu('));
    expect(menu).toMatch(/useEscFecha\(open, close, buttonRef\)/);
  });
});
