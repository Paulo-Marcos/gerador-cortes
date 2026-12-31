import { QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar, montarComElementos, type No } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { ToastProvider } from '@/components/ui/toaster';
import { DEFAULT_YOUTUBE_LAYOUT } from '@/shared/palco/youtubeLayout';
import { YoutubeLayoutPanel } from '../YoutubeLayoutPanel';

// O atalho "Definir ▾ → preset" da escada grava as telas, o fundo, a placa e o palco do preset (nome, @,
// cards). Sem o palco daquele nível lido, ele gravava só a primeira parte, sem avisar.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const PALCO = {
    canal_id: 'k1', estilo: 'atual', contorno_short: 9, fundo: 'grade', fundo_short: 'palco', estilo_da_legenda: 'contorno',
    cabecalho: { nome: 'Canal', handle: '@canal' }, placa: {}, cards: { ocultos: [] },
  };
  const respostas: Record<string, unknown> = {
    '/api/channels': { canais: [{ id: 'k1', ativo: true }] },
    '/api/channels/k1/palco': PALCO,
    'palco do corte': { origem: 'canal', efetivo: PALCO },
    'palco do projeto': { origem: 'canal', efetivo: PALCO },
    '/api/projetos/live1': { id: 'live1', layout_youtube_padrao: '{}' },
    '/api/settings': { youtube_layout_padrao_global: '{}' },
  };
  const estado = {
    presas: [] as string[],
    falham: [] as string[],
    soltar: [] as (() => void)[],
    gravados: [] as { onde: string; corpo: Record<string, unknown> }[],
  };
  const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status });
  globalThis.fetch = (async (pedido: Request) => {
    const url = new URL(pedido.url);
    const doEscopo = url.pathname.endsWith('/palco/do-escopo');
    if (pedido.method !== 'GET') {
      estado.gravados.push({ onde: url.pathname, corpo: JSON.parse(await pedido.text()) });
      return json(doEscopo ? respostas['palco do corte'] : url.pathname.endsWith('/palco') ? PALCO : respostas['/api/projetos/live1']);
    }
    const leitura = doEscopo ? (url.searchParams.get('corte_id') ? 'palco do corte' : 'palco do projeto') : url.pathname;
    if (estado.falham.includes(leitura)) return json({ detail: 'banco ocupado' }, 500);
    if (!respostas[leitura]) return new Promise<Response>(() => {});
    if (estado.presas.includes(leitura)) {
      return new Promise<Response>((r) => estado.soltar.push(() => r(json(respostas[leitura]))));
    }
    return json(respostas[leitura]);
  }) as typeof fetch;
  return estado;
});
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock('../PosicionamentoModal', () => ({ PosicionamentoModal: () => null }));
// O menu do Radix pede um DOM de verdade: aqui ele fica aberto, com a regra real do item desligado.
vi.mock('@/components/ui/menu', async (original) => {
  const { aoEscolherItem } = await original<typeof import('@/components/ui/menu')>();
  type Item = { children: React.ReactNode; desligado?: boolean; title?: string; onSelect?: (e: Event) => void };
  const Solto = ({ children }: { children: React.ReactNode }) => <>{children}</>;
  return {
    Menu: Solto, MenuTrigger: Solto, MenuContent: Solto, MenuRotulo: Solto, MenuSeparador: () => null,
    MenuItem: ({ children, desligado, title, onSelect }: Item) => (
      <button type="button" role="menuitem" title={title} aria-disabled={desligado || undefined}
        onClick={(e) => aoEscolherItem(desligado, e as unknown as Event, onSelect)}>
        {children}
      </button>
    ),
  };
});

const AVISO = 'Não consegui ler o palco';
const { compartilhada, fundo, placa } = DEFAULT_YOUTUBE_LAYOUT;
const preset = (nome: string, extra: object) => ({ id: nome, nome, tipo: 'posicionamento', payload: { compartilhada, fundo, placa, ...extra } });
const PRESETS = [preset('Com palco', { palco: { cards: { ocultos: ['conceito'] } } }), preset('Antigo', {})];

type Nivel = 'segmento' | 'corte' | 'projeto' | 'global';
const DEGRAU: Record<Nivel, number> = { segmento: 0, corte: 1, projeto: 2, global: 3 };
const LEITURA = { corte: 'palco do corte', projeto: 'palco do projeto', global: '/api/channels/k1/palco' } as const;
const NIVEIS = ['corte', 'projeto', 'global'] as const;

let tela: Tela;
const passar = async () => {
  await new Promise((r) => setTimeout(r, 20));
  await assentar();
};
const abrir = async () => {
  const layout = { ...DEFAULT_YOUTUBE_LAYOUT, modo_padrao: 'compartilhada' as const };
  const painel = (
    <YoutubeLayoutPanel corteId="c1" projetoId="live1" layout={layout} currentTime={0} duration={60} onSeek={() => undefined} />
  );
  tela = montarComElementos(
    <QueryClientProvider client={clienteSemRede((qc) => qc.setQueryData(['layout-presets', 'posicionamento'], PRESETS))}>
      <ToastProvider>
        <RouterProvider router={createMemoryRouter([{ path: '/', element: painel }])} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  await passar();
};
const item = (nivel: Nivel, nome: string): No =>
  tela.achar((n) => n.props.role === 'menuitem' && n.textContent === nome)[DEGRAU[nivel]];
const escolher = async (nivel: Nivel, nome: string) => {
  await tela.disparar(item(nivel, nome), 'onClick');
  await passar();
};
/** As telas do corte ficam em rascunho (o "Salvar" aparece); as dos outros níveis gravam na hora. */
const telasAplicadas = () =>
  tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent === 'Salvar').length +
  h.gravados.filter((g) => g.onde.endsWith('/render-config')).length;
const palcosGravados = () =>
  h.gravados.filter((g) => g.onde.includes('/palco')).map(({ corpo }) => {
    const palco = (corpo.componentes ?? corpo) as { cards: { ocultos: string[] } };
    return [corpo.escopo ?? 'global', palco.cards.ocultos];
  });

beforeEach(() => Object.assign(h, { presas: [], falham: [], soltar: [], gravados: [] }));
afterEach(() => tela.limpar());

it.each(NIVEIS)('no nível %s, o preset com palco espera a leitura e depois entra inteiro', async (nivel) => {
  h.presas = [LEITURA[nivel]];
  await abrir();
  await escolher(nivel, 'Com palco');
  expect([telasAplicadas(), palcosGravados()]).toEqual([0, []]);
  expect(item(nivel, 'Com palco').props.title).toContain('Espere o palco');
  expect(tela.texto()).not.toContain(AVISO);

  h.soltar.forEach((soltar) => soltar());
  await passar();
  expect(item(nivel, 'Com palco').props.title).toBeUndefined();
  await escolher(nivel, 'Com palco');
  expect([telasAplicadas(), palcosGravados()]).toEqual([1, [[nivel, ['conceito']]]]);
});

it.each<[string, (typeof NIVEIS)[number], string]>([
  ['do palco do corte', 'corte', LEITURA.corte],
  ['do palco do projeto', 'projeto', LEITURA.projeto],
  ['do palco do canal', 'global', LEITURA.global],
  ['dos canais', 'corte', '/api/channels'],
])('a falha na leitura %s avisa no menu, e tentar de novo solta o preset', async (_, nivel, leitura) => {
  h.falham = [leitura];
  await abrir();
  await escolher(nivel, 'Com palco');
  expect([telasAplicadas(), palcosGravados()]).toEqual([0, []]);
  expect(tela.texto()).toContain(AVISO);
  expect(item(nivel, 'Com palco').props.title).toContain('não foi lido');

  h.falham = [];
  await tela.disparar(tela.botao('Tentar de novo'), 'onClick');
  await passar();
  expect(tela.texto()).not.toContain(AVISO);
  await escolher(nivel, 'Com palco');
  expect([telasAplicadas(), palcosGravados()]).toEqual([1, [[nivel, ['conceito']]]]);
});

it.each(NIVEIS)('no nível %s, o preset antigo, sem palco, não espera a leitura', async (nivel) => {
  h.presas = [LEITURA[nivel]];
  await abrir();
  await escolher(nivel, 'Antigo');
  expect([telasAplicadas(), palcosGravados()]).toEqual([1, []]);
});

it('o segmento padrão não usa o palco: o preset entra sem esperar e não o grava', async () => {
  h.presas = Object.values(LEITURA);
  await abrir();
  await escolher('segmento', 'Com palco');
  expect([telasAplicadas(), palcosGravados()]).toEqual([1, []]);
});
