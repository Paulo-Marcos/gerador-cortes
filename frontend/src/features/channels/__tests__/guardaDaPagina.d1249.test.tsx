import { createContext, useContext, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';

// D-1249 (DIRECAO §8.2 Formulário): os quatro formulários de Configurações que ficaram
// fora da D-1205 também pedem confirmação ao sair com alteração. A tela é a de verdade,
// num roteador de dados em memória; as outras seções saem de cena.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/tabs', () => {
  const Trocar = createContext<(aba: string) => void>(() => {});
  return {
    Tabs: (p: { onValueChange: (aba: string) => void; children: ReactNode }) => (
      <Trocar.Provider value={p.onValueChange}>{p.children}</Trocar.Provider>
    ),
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
vi.mock('@/features/settings', async () => ({
  AppSettingsControls: () => null,
  ModelosDeIa: () => null,
  NomeDoOperador: (await import('@/features/settings/NomeDoOperador')).NomeDoOperador,
}));
vi.mock('../PreRequisitosSection', () => ({ PreRequisitosSection: () => null }));
vi.mock('../ChannelThemeSection', () => ({ ChannelThemeSection: () => null }));
vi.mock('../EdicaoDoPalco', () => ({ PalcoComponentesSection: () => null }));
vi.mock('../FaixaDoShortSection', () => ({ FaixaDoShortSection: () => null }));
vi.mock('../EditorialSkillsSection', () => ({ EditorialSkillsSection: () => <p>lista de skills</p> }));
vi.mock('../useChannels', async (original) => ({
  ...(await original<typeof import('../useChannels')>()),
  useYoutubeAuthStatus: () => ({ data: undefined, refetch: () => undefined }),
}));

import { ChannelsPage } from '../ChannelsPage';

function dadosDaTela() {
  const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  qc.setQueryData(['canais'], { canais: [], ativo: '' });
  qc.setQueryData(['capa-chatgpt', 'configuracao'], {
    projeto_url: 'https://chatgpt.com/g/g-p-1/project',
    fichas: [],
    maximo_de_fichas: 10,
  });
  qc.setQueryData(['capa-chatgpt', 'estilo'], {
    protagonista: 'mascote',
    fotos_do_apresentador: [],
    maximo_de_fotos: 10,
    expressoes: [],
    luminancia_minima: 100,
    escuros_maximo: 30,
  });
  qc.setQueryData(['motivos-de-exclusao'], { motivos: [] });
  qc.setQueryData(['operador'], { nome: 'Ana' });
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
const campo = (name: string) => tela.achar((n) => n.nodeName === 'INPUT' && n.props.name === name)[0];

/**
 * Espera pelo SINAL, não por um número de ciclos (D-1243): o roteador redesenha em baixa
 * prioridade, e com a máquina cheia os ciclos fixos do `assentar` acabam antes da tela.
 */
async function ate(sinal: () => boolean) {
  const prazo = Date.now() + 3_000;
  while (!sinal() && Date.now() < prazo) await assentar();
}

async function abrir(entrada: string, input: string) {
  roteador = createMemoryRouter(
    [
      { path: '/canais', element: <ChannelsPage /> },
      { path: '/projetos', element: <p>outra tela</p> },
    ],
    { initialEntries: [entrada] },
  );
  tela = montarComElementos(
    <QueryClientProvider client={dadosDaTela()}>
      <ToastProvider>
        <RouterProvider router={roteador} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  await ate(() => Boolean(campo(input)));
}

async function mexer(input: string, valor: string, pendente = true) {
  await tela.digitar(campo(input), valor);
  await ate(() => String(campo(input).props.value) === valor && recarregarPergunta() === pendente);
}

/** `false` quando o navegador seguiria sem perguntar. */
function recarregarPergunta() {
  const evento = { prevented: false, returnValue: undefined as unknown, preventDefault: () => (evento.prevented = true) };
  avisosDeSaida.forEach((f) => f(evento));
  return evento.prevented;
}

async function navegar(para: string) {
  void roteador.navigate(para);
  await assentar();
}

type Saida = [string, () => Promise<unknown>, () => boolean];

const naAplicacao = () => tela.texto().includes('Configurações globais');
const noCanal = () => Boolean(botaoQueComeca('Skills editoriais'));
const OUTRA_ROTA: Saida = ['outra rota', () => navegar('/projetos'), () => tela.texto().includes('outra tela')];

/** Os formulários da visão do canal saem ao abrir uma seção, trocar de aba, de rota ou de URL. */
const SAIDAS_DO_CANAL: Saida[] = [
  ['um bloco-portal', () => clicar('Skills editoriais→'), () => tela.texto().includes('lista de skills')],
  ['a aba Aplicação', () => clicar('Aplicação'), naAplicacao],
  OUTRA_ROTA,
  ['a URL da aba (o voltar do navegador)', () => navegar('/canais?aba=aplicacao'), naAplicacao],
];

const SAIDAS_DA_APLICACAO: Saida[] = [
  ['a aba Canal ativo', () => clicar('Canal ativo'), noCanal],
  OUTRA_ROTA,
  ['a URL da aba (o voltar do navegador)', () => navegar('/canais'), noCanal],
];

interface Formulario {
  nome: string;
  entrada: string;
  saidas: Saida[];
  input: string;
  salvo: string;
  mexido: string;
}

const noCanalAtivo = { entrada: '/canais', saidas: SAIDAS_DO_CANAL };

const FORMULARIOS: Formulario[] = [
  {
    ...noCanalAtivo,
    nome: 'Capas no ChatGPT · link do projeto',
    input: 'projeto_url',
    salvo: 'https://chatgpt.com/g/g-p-1/project',
    mexido: 'https://chatgpt.com/g/g-p-2/project',
  },
  { ...noCanalAtivo, nome: 'Estilo das capas · luz mínima', input: 'luminancia_minima', salvo: '100', mexido: '120' },
  { ...noCanalAtivo, nome: 'Estilo das capas · pixels escuros', input: 'escuros_maximo', salvo: '30', mexido: '40' },
  { ...noCanalAtivo, nome: 'Motivos de exclusão · motivo novo', input: 'rotulo', salvo: '', mexido: 'Opinião' },
  {
    nome: 'Como o app chama você',
    entrada: '/canais?aba=aplicacao',
    saidas: SAIDAS_DA_APLICACAO,
    input: 'nome',
    salvo: 'Ana',
    mexido: 'Bia',
  },
];

const casos = FORMULARIOS.flatMap((f) => f.saidas.map((s) => [f.nome, s[0], f, s] as const));

describe.each(casos)('Configurações · %s → %s (D-1249)', (_, __, formulario, [, sair, saiu]) => {
  it('com alteração pergunta; "Continuar editando" mantém o digitado e "Descartar" vai embora', async () => {
    await abrir(formulario.entrada, formulario.input);
    await mexer(formulario.input, formulario.mexido);

    await sair();
    await ate(perguntou);
    expect(perguntou()).toBe(true);
    expect(saiu()).toBe(false);

    await clicar('Continuar editando');
    await ate(() => !perguntou());
    expect(perguntou()).toBe(false);
    expect(saiu()).toBe(false);
    expect(String(campo(formulario.input).props.value)).toBe(formulario.mexido);

    await sair();
    await ate(perguntou);
    await clicar('Descartar');
    await ate(() => saiu() && !perguntou());
    expect(perguntou()).toBe(false);
    expect(saiu()).toBe(true);
  });
});

// Uma tela de cada aba, com todos os formulários dela montados e intocados.
describe.each([
  ['no canal ativo', '/canais', 'projeto_url', SAIDAS_DO_CANAL],
  ['na Aplicação', '/canais?aba=aplicacao', 'nome', SAIDAS_DA_APLICACAO],
] as const)('sem alteração, %s (D-1249)', (_, entrada, input, saidas) => {
  it.each(saidas)('%s não pergunta', async (__, sair, saiu) => {
    await abrir(entrada, input);
    await sair();
    await ate(saiu);
    expect(perguntou()).toBe(false);
    expect(saiu()).toBe(true);
  });
});

describe.each(FORMULARIOS.map((f) => [f.nome, f] as const))('Configurações · %s (D-1249)', (_, formulario) => {
  it('recarregar ou fechar a janela só avisa com alteração pendente, e desfazer solta', async () => {
    await abrir(formulario.entrada, formulario.input);
    expect(recarregarPergunta()).toBe(false);
    await mexer(formulario.input, formulario.mexido);
    expect(recarregarPergunta()).toBe(true);
    await mexer(formulario.input, formulario.salvo, false);
    expect(recarregarPergunta()).toBe(false);
  });
});

describe('o que não é alteração (D-1249)', () => {
  it.each([
    ['projeto_url', '  https://chatgpt.com/g/g-p-1/project  ', '/canais'],
    ['rotulo', '   ', '/canais'],
    ['nome', ' Ana ', '/canais?aba=aplicacao'],
  ])('só espaço em volta em %s não prende a saída: o Salvar também não o vê', async (input, valor, entrada) => {
    await abrir(entrada, input);
    await mexer(input, valor, false);
    expect(recarregarPergunta()).toBe(false);
  });
});
