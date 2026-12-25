import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { useShortcuts, type ShortcutBinding } from '@/shared/atalhos/shortcuts';
import { shortcutFromRegistry } from '@/shared/atalhos/shortcutsRegistry';
import { useAtalhosDeHistorico, visitar } from '../historicoDaCasca';
import { useAtalhosDaCasca } from '../useAtalhosDaCasca';

// Na Curadoria do Fire, Ctrl+K e Ctrl+J mudavam a velocidade E abriam a busca ou a gaveta da
// fila. A casca monta antes da tela e o Fire não publica barra, então nada a registrava de
// novo: ela via a tecla antes de a tela marcá-la como tratada.

type Ouvinte = (e: unknown) => void;

/** O `window` no que importa: a captura roda antes, e cada fase lê a lista ao começar. */
function teclado() {
  let ouvintes: { f: Ouvinte; captura: boolean }[] = [];
  const mesmo = (f: Ouvinte, captura: boolean) => (o: { f: Ouvinte; captura: boolean }) =>
    o.f === f && o.captura === captura;
  return {
    addEventListener: (tipo: string, f: Ouvinte, captura = false) => {
      if (tipo === 'keydown' && !ouvintes.some(mesmo(f, captura))) ouvintes.push({ f, captura });
    },
    removeEventListener: (_tipo: string, f: Ouvinte, captura = false) => {
      ouvintes = ouvintes.filter((o) => !mesmo(f, captura)(o));
    },
    ligados: () => ouvintes.length,
    ctrl: (key: string) => {
      const e = {
        key, code: '', ctrlKey: true, metaKey: false, altKey: false, shiftKey: false, target: null,
        defaultPrevented: false,
        preventDefault() {
          this.defaultPrevented = true;
        },
      };
      for (const captura of [true, false])
        ouvintes.filter((o) => o.captura === captura).forEach((o) => o.f(e));
      return e;
    },
  };
}

const global = globalThis as unknown as Record<string, unknown>;
let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
  vi.unstubAllGlobals();
});

const casca = { trilho: vi.fn(), busca: vi.fn(), fila: vi.fn(), navegar: vi.fn() };
const SEM_BARRA = {};
function Casca() {
  useAtalhosDaCasca(casca.trilho, casca.busca, casca.fila, SEM_BARRA);
  useAtalhosDeHistorico(casca.navegar);
  return null;
}
function Tela({ atalhos }: { atalhos: ShortcutBinding[] }) {
  useShortcuts(atalhos);
  return null;
}

/** Como no app: a casca está de pé quando a tela chega. */
async function abrir(atalhos: ShortcutBinding[]) {
  vi.clearAllMocks();
  vi.stubGlobal('HTMLElement', class {});
  vi.stubGlobal('HTMLInputElement', class {});
  vi.stubGlobal('HTMLTextAreaElement', class {});
  vi.stubGlobal('HTMLSelectElement', class {});
  const montagem = montar([<Casca key="casca" />, <Tela key="tela" atalhos={atalhos} />]);
  const teclas = teclado();
  // Os efeitos ainda não rodaram: o teclado deles cai aqui.
  global.addEventListener = teclas.addEventListener;
  global.removeEventListener = teclas.removeEventListener;
  (global.document as Record<string, unknown>).querySelector = () => null;
  await assentar();
  limpar = montagem.limpar;
  return { ...teclas, desmontar: montagem.desmontar };
}

describe('a tecla que a tela trata não chega à casca', () => {
  it('Fire: Ctrl+K e Ctrl+J só mudam a velocidade', async () => {
    const menos = vi.fn();
    const mais = vi.fn();
    const teclas = await abrir([
      shortcutFromRegistry('shorts.speedDown', menos),
      shortcutFromRegistry('shorts.speedUp', mais),
    ]);
    teclas.ctrl('k');
    teclas.ctrl('j');
    teclas.ctrl('k');
    expect(mais).toHaveBeenCalledTimes(2);
    expect(menos).toHaveBeenCalledOnce();
    expect(casca.busca).not.toHaveBeenCalled();
    expect(casca.fila).not.toHaveBeenCalled();
  });

  it('a tecla que a tela não usa segue da casca, uma vez por toque', async () => {
    const teclas = await abrir([]);
    teclas.ctrl('k');
    teclas.ctrl('j');
    teclas.ctrl('b');
    expect(casca.busca).toHaveBeenCalledOnce();
    expect(casca.fila).toHaveBeenCalledOnce();
    expect(casca.trilho).toHaveBeenCalledOnce();
  });

  it('comando reatribuído para Ctrl+[ não volta de tela junto', async () => {
    const comando = vi.fn();
    const ligado = { ...shortcutFromRegistry('shorts.salvar', comando), key: '[', mod: 'ctrl' as const };
    const lugar = (to: string) => ({ to, rotulo: to, icone: 'list' as const, tipo: 'tela' });
    const teclas = await abrir([ligado]);
    visitar(lugar('/a'));
    visitar(lugar('/b'));
    teclas.ctrl('[');
    expect(comando).toHaveBeenCalledOnce();
    expect(casca.navegar).not.toHaveBeenCalled();
  });

  it('ao desmontar, não sobra ouvinte', async () => {
    const teclas = await abrir([]);
    expect(teclas.ligados()).toBeGreaterThan(0);
    teclas.desmontar();
    await assentar();
    expect(teclas.ligados()).toBe(0);
  });
});
