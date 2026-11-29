import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { GlobalRailProps } from '../GlobalRail';
import { TrilhoComAvisos } from '../UpgradeShell';
import { useSincronia, type Sincronia } from '../useSincronia';

// D-1166 · A leitura da sincronização mora no aviso, então só ele re-renderiza a cada busca
// do app; e o `useSincronia` de fato espera antes de dizer "atualizando".
//
// O render de servidor não roda efeito nem re-render: aqui roda o React DOM de verdade sobre
// um DOM mínimo (o mesmo caminho do `useFocoDoModal.test.tsx`).

const rendersDoTrilho = vi.hoisted(() => ({ total: 0 }));

// O trilho vira um contador que desenha só o pé: a pergunta é quantas vezes a casca o redesenha.
vi.mock('../GlobalRail', async (original) => ({
  ...(await original<typeof import('../GlobalRail')>()),
  GlobalRail: (props: GlobalRailProps) => {
    rendersDoTrilho.total += 1;
    return <>{props.sincronia}</>;
  },
}));
vi.mock('@/features/novidades/useNovidades', () => ({ useAvisosDasNovidades: () => ({}) }));

class No {
  childNodes: No[] = [];
  parentNode: No | null = null;
  atributos = new Map<string, string>();
  style = { setProperty() {} };
  namespaceURI = 'http://www.w3.org/1999/xhtml';
  nodeValue = '';
  constructor(
    readonly nodeType: number,
    readonly nodeName: string,
    readonly ownerDocument: unknown,
  ) {}
  get tagName() {
    return this.nodeName;
  }
  get firstChild() {
    return this.childNodes[0] ?? null;
  }
  set textContent(texto: string) {
    this.childNodes = [];
    this.nodeValue = texto;
  }
  get textContent(): string {
    return this.childNodes.length ? this.childNodes.map((f) => f.textContent).join('') : this.nodeValue;
  }
  setAttribute(nome: string, valor: string) {
    this.atributos.set(nome, String(valor));
  }
  removeAttribute(nome: string) {
    this.atributos.delete(nome);
  }
  appendChild(filho: No) {
    this.insertBefore(filho, null);
  }
  insertBefore(filho: No, antesDe: No | null) {
    filho.parentNode?.removeChild(filho);
    const i = antesDe ? this.childNodes.indexOf(antesDe) : this.childNodes.length;
    this.childNodes.splice(i, 0, filho);
    filho.parentNode = this;
  }
  removeChild(filho: No) {
    this.childNodes.splice(this.childNodes.indexOf(filho), 1);
    filho.parentNode = null;
  }
  addEventListener() {}
  removeEventListener() {}
  /** O primeiro nó, aqui ou abaixo, que tem o atributo. */
  achar(atributo: string): No | undefined {
    if (this.atributos.has(atributo)) return this;
    for (const filho of this.childNodes) {
      const achado = filho.achar(atributo);
      if (achado) return achado;
    }
    return undefined;
  }
}

const global = globalThis as Record<string, unknown>;
let raiz: Root;
let container: No;

beforeEach(() => {
  // Só o relógio do `setTimeout`: é o da espera e o das notificações do TanStack Query.
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  const documento: Record<string, unknown> = {
    nodeType: 9,
    addEventListener() {},
    removeEventListener() {},
  };
  documento.createElement = (tag: string) => new No(1, tag.toUpperCase(), documento);
  documento.createElementNS = (_: string, tag: string) => new No(1, tag, documento);
  documento.createTextNode = (texto: string) => {
    const no = new No(3, '#text', documento);
    no.nodeValue = texto;
    return no;
  };
  global.window = globalThis;
  global.document = documento;
  global.HTMLIFrameElement = class {};
  global.IS_REACT_ACT_ENVIRONMENT = true;
  container = new No(1, 'DIV', documento);
  raiz = createRoot(container as unknown as HTMLElement);
  rendersDoTrilho.total = 0;
});

afterEach(async () => {
  await act(async () => raiz.unmount());
  delete global.window;
  delete global.document;
  delete global.HTMLIFrameElement;
  delete global.IS_REACT_ACT_ENVIRONMENT;
  vi.useRealTimers();
});

const passar = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
const montar = (qc: QueryClient, tela: React.ReactNode) =>
  act(async () => raiz.render(<QueryClientProvider client={qc}>{tela}</QueryClientProvider>));

/** Uma busca que só acaba quando o teste manda. */
async function buscar(qc: QueryClient) {
  let acabar = () => {};
  const pronta = new Promise<number>((resolve) => (acabar = () => resolve(1)));
  await act(async () => void qc.fetchQuery({ queryKey: ['live'], queryFn: () => pronta }));
  await passar(0);
  return async () => {
    await act(async () => acabar());
    await passar(0);
  };
}

describe('useSincronia passa o estado bruto pela espera', () => {
  const vistos: Sincronia[] = [];
  function Sonda({ esperaMs }: { esperaMs?: number }) {
    vistos.push(useSincronia(esperaMs));
    return null;
  }
  beforeEach(() => void (vistos.length = 0));

  it('a busca só vira "atualizando" depois da espera inteira, e volta na hora quando acaba', async () => {
    const qc = new QueryClient();
    await montar(qc, <Sonda />);
    const acabar = await buscar(qc);
    await passar(599);
    expect(vistos.at(-1)).toBe('sincronizado');
    expect(vistos).not.toContain('atualizando');
    await passar(1);
    expect(vistos.at(-1)).toBe('atualizando');
    await acabar();
    expect(vistos.at(-1)).toBe('sincronizado');
  });

  it('a busca curta nunca aparece: o fim dela cancela a espera', async () => {
    const qc = new QueryClient();
    await montar(qc, <Sonda />);
    const acabar = await buscar(qc);
    await passar(100);
    await acabar();
    await passar(2000);
    expect(vistos).not.toContain('atualizando');
  });

  it('a espera pedida por quem chama é a que vale', async () => {
    const qc = new QueryClient();
    await montar(qc, <Sonda esperaMs={2000} />);
    await buscar(qc);
    await passar(1999);
    expect(vistos).not.toContain('atualizando');
    await passar(1);
    expect(vistos.at(-1)).toBe('atualizando');
  });
});

describe('a cada busca, só o aviso re-renderiza', () => {
  const trilho = (expandido: boolean) => (
    <TrilhoComAvisos expandido={expandido} onAlternar={() => {}} telaAtual="biblioteca" menu={{ producao: [], inteligencia: [], ferramentas: [] }} />
  );
  const estado = () => container.achar('data-sincronia')?.atributos.get('data-sincronia');

  it('o aviso acompanha a busca inteira e o trilho não é redesenhado nenhuma vez', async () => {
    const qc = new QueryClient();
    await montar(qc, trilho(true));
    const antes = rendersDoTrilho.total;
    expect(estado()).toBe('sincronizado');

    const acabar = await buscar(qc);
    await passar(599);
    expect(estado()).toBe('sincronizado'); // é o hook COM espera que o aviso lê
    await passar(1);
    expect(estado()).toBe('atualizando');
    expect(container.textContent).toContain('Atualizando');
    await acabar();
    expect(estado()).toBe('sincronizado');

    expect(rendersDoTrilho.total).toBe(antes);
  });

  it('a casca diz ao aviso a largura do trilho: recolhido, só o leitor de tela lê o rótulo', async () => {
    const qc = new QueryClient();
    await montar(qc, trilho(true));
    expect(container.textContent).toBe('SincronizadoSincronizado'); // o selo e a região
    await montar(qc, trilho(false));
    expect(container.textContent).toBe('Sincronizado'); // só a região
  });
});
