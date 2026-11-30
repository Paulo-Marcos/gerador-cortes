import { createContext, useContext, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';

// D-1205 (DIRECAO §8.2 Formulário): os formulários que moram direto na página de
// Configurações também pedem confirmação ao sair com alteração. A tela é a de verdade,
// num roteador de dados em memória (o `useBlocker` roda de fato); as seções que não são
// formulário daqui saem de cena.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

const h = vi.hoisted(() => ({ ativacao: undefined as string | undefined }));

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/tabs', () => {
  const Trocar = createContext<(aba: string) => void>(() => {});
  return {
    Tabs: (p: { activationMode?: string; onValueChange: (aba: string) => void; children: ReactNode }) => {
      h.ativacao = p.activationMode;
      return <Trocar.Provider value={p.onValueChange}>{p.children}</Trocar.Provider>;
    },
    TabsList: ({ children }: { children: ReactNode }) => <div>{children}</div>,
    TabsTrigger: ({ value, children }: { value: string; children: ReactNode }) => {
      const trocar = useContext(Trocar);
      return (
        <button type="button" onClick={() => trocar(value)}>
          {children}
        </button>
      );
    },
  };
});
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('@/upgrade/AparenciaDaCasca', () => ({ AparenciaDaCasca: () => null }));
vi.mock('@/features/settings', () => ({ AppSettingsControls: () => null, ModelosDeIa: () => null, NomeDoOperador: () => null }));
vi.mock('../PreRequisitosSection', () => ({ PreRequisitosSection: () => null }));
vi.mock('../ChannelThemeSection', () => ({ ChannelThemeSection: () => null }));
vi.mock('../EdicaoDoPalco', () => ({ PalcoComponentesSection: () => null }));
vi.mock('../MotivosDeExclusaoSection', () => ({ MotivosDeExclusaoSection: () => null }));
vi.mock('../EditorialSkillsSection', () => ({ EditorialSkillsSection: () => <p>lista de skills</p> }));
vi.mock('@/features/capa-chatgpt/CapaChatgptSection', () => ({ CapaChatgptSection: () => null }));
vi.mock('@/features/capa-chatgpt/EstiloDaCapaSection', () => ({ EstiloDaCapaSection: () => null }));
vi.mock('../useChannels', async (original) => ({
  ...(await original<typeof import('../useChannels')>()),
  useYoutubeAuthStatus: () => ({ data: undefined, refetch: () => undefined }),
}));

import { ChannelsPage } from '../ChannelsPage';

const parametros = { blocos: ['12:00'], itens_por_bloco: 1, teto_por_dia: 2, intervalo_minimo_min: 15, dias_ativos: [0, 1] };

function dadosDaTela() {
  const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  qc.setQueryData(['canais'], { canais: [], ativo: '' });
  qc.setQueryData(['faixa-do-short'], { duracao_min_seg: 15, duracao_max_seg: 90, padrao_min_seg: 15, padrao_max_seg: 90 });
  qc.setQueryData(['ranking-pesos'], {
    criterios: [{ key: 'views', rotulo: 'Views', descricao: 'd', eh_peso: true, valor: 0.5, valor_default: 0.5 }],
  });
  qc.setQueryData(['escalonamento-publicacao'], {
    faixas: [],
    dias_da_semana: ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'],
    publico_personalizado: false,
    destinos: [{ destino: 'youtube', rotulo: 'YouTube', personalizado: false, parametros, padrao: parametros }],
  });
  return qc;
}

let tela: ReturnType<typeof montarComElementos>;
let roteador: ReturnType<typeof createMemoryRouter>;
const avisosDeSaida = new Set<(e: object) => void>();

beforeEach(() => {
  avisosDeSaida.clear();
  vi.stubGlobal('addEventListener', (tipo: string, f: (e: object) => void) => tipo === 'beforeunload' && avisosDeSaida.add(f));
  vi.stubGlobal('removeEventListener', (_: string, f: (e: object) => void) => avisosDeSaida.delete(f));
});
afterEach(async () => {
  await tela.limpar();
  roteador.dispose();
  vi.unstubAllGlobals();
});

const botaoQueComeca = (rotulo: string) =>
  tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.trim().startsWith(rotulo))[0];
const clicar = (rotulo: string) => tela.disparar(botaoQueComeca(rotulo), 'onClick');
const perguntou = () => tela.texto().includes('Descartar alterações?');

async function abrir(portal?: string) {
  roteador = createMemoryRouter(
    [
      { path: '/canais', element: <ChannelsPage /> },
      { path: '/projetos', element: <p>outra tela</p> },
    ],
    { initialEntries: ['/canais'] },
  );
  tela = montarComElementos(
    <QueryClientProvider client={dadosDaTela()}>
      <ToastProvider>
        <RouterProvider router={roteador} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  await assentar();
  if (portal) await clicar(portal);
}

/** `false` quando o navegador seguiria sem perguntar. */
function recarregarPergunta() {
  const evento = { prevented: false, returnValue: undefined as unknown, preventDefault: () => (evento.prevented = true) };
  avisosDeSaida.forEach((f) => f(evento));
  return evento.prevented;
}

const campo = (id: string) => tela.porId(id);
const hora = () => tela.achar((n) => /^seg 0h:/.test(String(n.props['aria-label'])))[0];

interface Formulario {
  /** O bloco-portal que abre a seção; sem ele, o formulário está na visão principal. */
  portal?: string;
  mexer: () => Promise<unknown>;
  /** O que a tela mostra do que foi mexido, para provar que nada se perdeu. */
  valor: () => unknown;
  mexido: unknown;
}

const FORMULARIOS: [string, Formulario][] = [
  [
    'Duração dos shorts',
    { mexer: () => tela.digitar(campo('faixa-short-min'), '20'), valor: () => campo('faixa-short-min').props.value, mexido: '20' },
  ],
  [
    'Blocos por rede',
    {
      portal: 'Horários de publicação',
      mexer: () => tela.digitar(campo('youtube-itens'), '3'),
      valor: () => campo('youtube-itens').props.value,
      mexido: 3,
    },
  ],
  [
    'Quando o público está lá',
    {
      portal: 'Horários de publicação',
      mexer: () => tela.disparar(hora(), 'onClick'),
      valor: () => hora().props['aria-label'],
      mexido: 'seg 0h: forte',
    },
  ],
  [
    'Pesos do ranking',
    {
      portal: 'Pesos do ranking',
      mexer: () => tela.digitar(campo('ranking-peso-views'), '0.7'),
      valor: () => campo('ranking-peso-views').props.value,
      mexido: '0.7',
    },
  ],
];

/** As portas que o app abre por dentro (a rota e a janela têm testes próprios abaixo). */
function saidas(f: Formulario): [string, () => Promise<unknown>, () => boolean][] {
  const naAplicacao = () => tela.texto().includes('Configurações globais');
  const porta: [string, () => Promise<unknown>, () => boolean] = f.portal
    ? ['o voltar de seção', () => clicar('Canal ativo ·'), () => Boolean(botaoQueComeca('Skills editoriais'))]
    : ['um bloco-portal', () => clicar('Skills editoriais→'), () => tela.texto().includes('lista de skills')];
  return [
    porta,
    ['a aba Aplicação', () => clicar('Aplicação'), naAplicacao],
    [
      'outra rota',
      async () => {
        void roteador.navigate('/projetos');
        await assentar();
      },
      () => tela.texto().includes('outra tela'),
    ],
    [
      'a URL da aba (o voltar do navegador)',
      async () => {
        void roteador.navigate('/canais?aba=aplicacao');
        await assentar();
      },
      naAplicacao,
    ],
  ];
}

describe.each(FORMULARIOS)('Configurações · %s (D-1205)', (_, formulario) => {
  it.each([0, 1, 2, 3])('sem alteração, a saída %i não pergunta', async (i) => {
    await abrir(formulario.portal);
    const [, sair, saiu] = saidas(formulario)[i];
    await sair();
    expect(perguntou()).toBe(false);
    expect(saiu()).toBe(true);
  });

  it.each([0, 1, 2, 3])('com alteração, a saída %i pergunta; "Continuar editando" mantém', async (i) => {
    await abrir(formulario.portal);
    await formulario.mexer();
    const [, sair, saiu] = saidas(formulario)[i];

    await sair();
    expect(perguntou()).toBe(true);
    expect(saiu()).toBe(false);

    await clicar('Continuar editando');
    expect(perguntou()).toBe(false);
    expect(saiu()).toBe(false);
    expect(formulario.valor()).toEqual(formulario.mexido);
  });

  it.each([0, 1, 2, 3])('com alteração, "Descartar" na saída %i vai embora, perguntando uma vez só', async (i) => {
    await abrir(formulario.portal);
    await formulario.mexer();
    const [, sair, saiu] = saidas(formulario)[i];

    await sair();
    await clicar('Descartar');

    expect(perguntou()).toBe(false);
    expect(saiu()).toBe(true);
  });

  it('recarregar ou fechar a janela só avisa com alteração pendente', async () => {
    await abrir(formulario.portal);
    expect(recarregarPergunta()).toBe(false);
    await formulario.mexer();
    expect(recarregarPergunta()).toBe(true);
  });
});

describe('a guarda da página (D-1205)', () => {
  it('desfazer o que mudou solta a saída', async () => {
    await abrir();
    await tela.digitar(campo('faixa-short-min'), '20');
    await tela.digitar(campo('faixa-short-min'), '15');
    await clicar('Aplicação');
    expect(perguntou()).toBe(false);
  });

  it('a aba não se abre só por ganhar o foco: devolver o foco a ela não reperguntaria sem fim', async () => {
    await abrir();
    expect(h.ativacao).toBe('manual');
  });
});
