// D-1232 (DIRECAO §8.1): o que a medida no pixel da D-1206 achou além do pedido dela. Com a
// capa branca no Escuro, ficavam abaixo de 4,5:1 o estado vazio de Metadados, as peças da
// linha do topo e a lista de cortes. Fora da aurora, junto: a tecla "↵" da primária, o chip
// de estado e o "etapas da live" da Biblioteca.
//
// O molde é o `textosSobreAurora.d1206`: cada texto herda a PILHA de superfícies dos pais, e
// as cores saem do `tokens.css`. Aqui entram mais três superfícies: a cápsula de vidro da
// casca (`cc-vidro-casca`), o fundo tingido do `Selo` (a cor do tom a 13%) e o do chip de
// estado, cuja cor chega por variável CSS.
//
// O modelo ERRA no fundo ou na cor que não conhece. Calado, ele mediria a linha marcada
// (`bg-iris-suave`) como painel puro e daria verde: foi o que a auditoria do PR achou.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { MetadataCard } from '@/features/metadata/MetadataCard';
import { metadataKey } from '@/features/metadata/useMetadataCard';
import { acoesDoWorkspace } from '@/features/projeto-detalhe/acoesDoWorkspace';
import { chipDaProntidao } from '@/features/projeto-detalhe/rodapeDoWorkspace';
import { CartaoContinue } from '@/features/projetos/CartaoContinue';
import type { Corte, Projeto } from '@/types/models';
import { ActionBar } from '@/upgrade/ActionBar';
import { LinhaDoTopo } from '@/upgrade/LinhaDoTopo';
import { ChipDeEstado } from '@/upgrade/PontaDaBarra';
import { TrilhaDeEtapas } from '@/upgrade/TrilhaDeEtapas';
import type { EtapaDaTrilha } from '@/upgrade/trilhaDaLive';

const { h, mutacao } = vi.hoisted(() => ({
  h: { cortes: [] as unknown[], exportados: [] as unknown[], marcados: [] as string[] },
  mutacao: () => ({ mutate: () => {}, isPending: false }),
}));

// A caixinha é estado da tela, e o HTML estático não clica: quem marca é o teste.
vi.mock('@/features/projeto-detalhe/cortesDoWorkspace', async (original) => ({
  ...(await original<typeof import('@/features/projeto-detalhe/cortesDoWorkspace')>()),
  selecionadosVisiveis: () => new Set(h.marcados),
}));
vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => {},
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({
    data: { id: 'p1', status: 'analisado', titulo_live: 'Planejamento de canal', duracao_segundos: 7200 },
    refetch: vi.fn(),
  }),
  useExportStatus: () => ({ data: { cortes: h.exportados }, refetch: vi.fn() }),
  useProjetoProgressoWS: () => ({}),
  useAbrirPastaProjeto: mutacao,
  useAbrirPasta: mutacao,
  useRefazerTranscricao: mutacao,
  useAnalisarDesviosTodos: () => ({ disparar: vi.fn(), disparado: false }),
  useUploadYouTube: mutacao,
  useMarcarPublicadoYouTube: mutacao,
  useLiberarPublicacao: mutacao,
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCortesProjeto: () => ({ data: h.cortes, isError: false, error: null, refetch: vi.fn() }),
  useReordenarCortes: mutacao,
  useAprovar: mutacao,
  useAtualizarCorte: mutacao,
}));
vi.mock('@/features/shorts/useFires', () => ({ useFires: () => ({ data: undefined }) }));
vi.mock('@/features/diarizacao/useDiarizacao', () => ({ useAnaliseClaudeEmAndamento: () => false }));
vi.mock('@/hooks/useWarmupWaveforms', () => ({ useWarmupWaveforms: () => undefined }));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));
vi.mock('@/features/editor/AdicionarCorteModal', () => ({ AdicionarCorteModal: () => null }));
vi.mock('@/features/projeto-detalhe/AnaliseIaModal', () => ({ AnaliseIaModal: () => null }));
vi.mock('@/features/projeto-detalhe/AuditoriaAnaliseModal', () => ({ AuditoriaAnaliseModal: () => null }));
vi.mock('@/features/projeto-detalhe/PublicarMassaModal', () => ({ PublicarMassaModal: () => null }));
vi.mock('@/features/projeto-detalhe/PublicarTiktokModal', () => ({ PublicarTiktokModal: () => null }));

const { default: WorkspaceProjetoPage } = await import('@/features/projeto-detalhe/WorkspaceProjetoPage');

// ── as cores ─────────────────────────────────────────────────────
const lerCss = (arquivo: string) => readFileSync(resolve(__dirname, arquivo), 'utf-8');
const tokensCss = lerCss('../tokens.css');
const indexCss = lerCss('../../index.css');

type Rgb = [number, number, number];
type Rgba = [number, number, number, number];

function tema(seletor: string) {
  const i = tokensCss.indexOf(seletor);
  if (i < 0) throw new Error(`bloco ausente: ${seletor}`);
  const corpo = tokensCss.slice(tokensCss.indexOf('{', i) + 1, tokensCss.indexOf('}', i));
  const tokens = new Map([...corpo.matchAll(/(--cc-[\w-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
  const valor = (nome: string) => {
    const v = tokens.get(`--cc-${nome}`);
    if (!v) throw new Error(`token ausente: --cc-${nome}`);
    return v;
  };
  const cor = (nome: string): Rgba => {
    const v = valor(nome);
    const hex = v.match(/^#([0-9a-f]{6})$/i);
    if (hex) {
      const n = parseInt(hex[1], 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1];
    }
    const [r, g, b, a = 1] = v.slice(v.indexOf('(') + 1, v.lastIndexOf(')')).split(',').map(Number);
    return [r, g, b, a];
  };
  return { cor, numero: (nome: string) => Number(valor(nome)) };
}

type Tema = ReturnType<typeof tema>;

const TEMAS = { escuro: tema(":root[data-theme='dark']"), claro: tema(":root[data-theme='light']") };

const sobre = ([r, g, b, a]: Rgba, f: Rgb): Rgb => [r * a + f[0] * (1 - a), g * a + f[1] * (1 - a), b * a + f[2] * (1 - a)];

function contraste(a: Rgb, b: Rgb): number {
  const lum = (c: Rgb) => {
    const [r, g, bl] = c.map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

/** Branca e preta são os extremos de luminância de uma capa: cobrem qualquer imagem (D-1196). */
const CAPAS: Rgb[] = [
  [255, 255, 255],
  [0, 0, 0],
];

function fundosDaAurora(t: Tema): Rgb[] {
  const bg = t.cor('bg').slice(0, 3) as Rgb;
  const comIris = sobre(t.cor('halo-iris'), bg);
  const bases = [bg, comIris, sobre(t.cor('halo-menta'), bg), sobre(t.cor('halo-menta'), comIris)];
  return CAPAS.flatMap((capa) => bases.map((base) => sobre([...capa, t.numero('aurora-forca')], base)));
}

/** Sem capa (Biblioteca) ficam os halos, um de cada vez: eles não se cruzam (D-1212). */
function fundosDosHalos(t: Tema): Rgb[] {
  const bg = t.cor('bg').slice(0, 3) as Rgb;
  return [bg, sobre(t.cor('halo-iris'), bg), sobre(t.cor('halo-menta'), bg)];
}

// ── o HTML ───────────────────────────────────────────────────────
type No = { classes: string[]; estilo: string };
type Texto = { texto: string; pais: No[] };

/** Cada texto do HTML com as classes e o `style` de todos os pais, de fora para dentro. */
function textosDo(elemento: ReactElement): Texto[] {
  const html = renderToStaticMarkup(elemento);
  const achados: Texto[] = [];
  const pilha: No[] = [];
  for (const m of html.replace(/<!-- -->/g, '').matchAll(/<(\/?)([a-zA-Z][\w-]*)([^>]*?)(\/?)>|([^<]+)/g)) {
    const [, fecha, tag, atributos, sozinho, solto] = m;
    if (solto !== undefined) {
      if (solto.trim()) achados.push({ texto: solto.trim(), pais: [...pilha] });
    } else if (fecha) pilha.pop();
    else if (!sozinho && !/^(img|input|br|hr|meta|link)$/.test(tag))
      pilha.push({
        classes: (/\sclass="([^"]*)"/.exec(atributos)?.[1] ?? '').replace(/&amp;/g, '&').split(/\s+/),
        estilo: /\sstyle="([^"]*)"/.exec(atributos)?.[1] ?? '',
      });
  }
  return achados;
}

const SUPERFICIE = /^bg-(painel-solido|painel|vidro-3|vidro-2|vidro|poco|iris-suave)$/;
const COR_DO_TEXTO = /^text-(fg-3|fg-2|fg|iris-2|iris|ok|aviso|erro|info)$/;
const TINGIDO_DO_SELO = 'bg-[color-mix(in_srgb,var(--c)_13%,transparent)]';
const TINGIDO_DO_ESTADO = 'bg-[var(--estado-fundo)]';
const COR_POR_VARIAVEL = ['text-[color:var(--c)]', 'text-[var(--estado)]'];

/** As classes `bg-` e `text-` que o modelo entende ou que não pintam nada. */
const FUNDO_ENTENDIDO = (c: string) =>
  SUPERFICIE.test(c) || [TINGIDO_DO_SELO, TINGIDO_DO_ESTADO, 'bg-transparent'].includes(c);
const TEXTO_ENTENDIDO = (c: string) =>
  COR_DO_TEXTO.test(c) || COR_POR_VARIAVEL.includes(c) || /^text-(micro|pequeno|corpo|linha|secao|titulo|left|right|center)$/.test(c);

/** Em repouso e pairando; as outras variantes (`active:`, `disabled:`…) são outros estados. */
function conferirConhecidas(classes: string[]) {
  for (const classe of classes) {
    const nua = classe.replace(/^hover:/, '');
    if (nua.startsWith('bg-') && !FUNDO_ENTENDIDO(nua)) throw new Error(`fundo que o teste não conhece: ${classe}`);
    if (nua.startsWith('text-') && !TEXTO_ENTENDIDO(nua)) throw new Error(`cor que o teste não conhece: ${classe}`);
  }
}
const TINTA = /color-mix\(in srgb, var\(--cc-([\w-]+)\) (\d+)%, transparent\)|var\(--cc-([\w-]+)\)/;

/** Uma camada: o token e, no fundo tingido, a opacidade dele. */
type Camada = { token: string; alfa?: number };

const variavel = (estilo: string, nome: string) => new RegExp(`--${nome}:([^;]+)`).exec(estilo)?.[1] ?? '';

/** O `--c` do `Selo`: a cor do tom, escolhida por classe. */
const tomDoSelo = (classes: string[]) =>
  classes.map((c) => /^\[--c:var\(--cc-([\w-]+)\)\]$/.exec(c)?.[1]).find(Boolean);

function camadaDe({ classes, estilo }: No, pairando: boolean): Camada | undefined {
  conferirConhecidas(classes);
  const acha = (prefixo: string) =>
    classes.map((c) => (c.startsWith(prefixo) ? SUPERFICIE.exec(c.slice(prefixo.length))?.[1] : undefined)).find(Boolean);
  const nome = (pairando ? acha('hover:') : undefined) ?? acha('');
  if (nome) return { token: nome };
  if (classes.includes('cc-vidro-casca')) return { token: 'painel' };
  if (classes.includes(TINGIDO_DO_SELO)) return { token: tomDoSelo(classes)!, alfa: 0.13 };
  if (classes.includes(TINGIDO_DO_ESTADO)) {
    const m = TINTA.exec(variavel(estilo, 'estado-fundo'));
    if (!m) throw new Error(`fundo de estado não entendido: ${estilo}`);
    return m[1] ? { token: m[1], alfa: Number(m[2]) / 100 } : { token: m[3] };
  }
  return undefined;
}

const superficies = (pais: No[], pairando: boolean): Camada[] =>
  pais.flatMap((no) => camadaDe(no, pairando) ?? []);

/** A cor do pai mais próximo que declara uma (pairando, a do `hover:` dele); sem nenhuma, `fg`. */
function corDe({ pais }: Texto, pairando = false): string {
  for (const { classes, estilo } of [...pais].reverse()) {
    conferirConhecidas(classes);
    if (classes.includes('text-[color:var(--c)]')) return tomDoSelo(classes)!;
    if (classes.includes('text-[var(--estado)]')) return TINTA.exec(variavel(estilo, 'estado'))![3];
    const acha = (prefixo: string) =>
      classes.map((c) => (c.startsWith(prefixo) ? COR_DO_TEXTO.exec(c.slice(prefixo.length))?.[1] : undefined)).find(Boolean);
    const cor = (pairando ? acha('hover:') : undefined) ?? acha('');
    if (cor) return cor;
  }
  return 'fg';
}

function tingir(t: Tema, { token, alfa }: Camada, fundo: Rgb): Rgb {
  const [r, g, b, a] = t.cor(token);
  return sobre([r, g, b, alfa ?? a], fundo);
}

/** O pior contraste do texto sobre os fundos dados, em repouso e pairando. */
function pior(t: Tema, achado: Texto, fundos: Rgb[]): number {
  return Math.min(
    ...[false, true].flatMap((pairando) =>
      fundos.map((aurora) => {
        const cor = corDe(achado, pairando);
        const fundo = superficies(achado.pais, pairando).reduce((f, camada) => tingir(t, camada, f), aurora);
        return contraste(sobre(t.cor(cor), fundo), fundo);
      }),
    ),
  );
}

function achar(textos: Texto[], quem: string | RegExp): Texto[] {
  const achados = textos.filter((t) => (typeof quem === 'string' ? t.texto === quem : quem.test(t.texto)));
  if (!achados.length) throw new Error(`texto não achado no HTML: ${quem}`);
  return achados;
}

function conferir(textos: Texto[], quem: (string | RegExp)[], fundos = fundosDaAurora) {
  describe.each(Object.entries(TEMAS))('tema %s', (_nome, t) => {
    it.each(quem.map((q) => [String(q), q] as const))('%s passa 4,5:1', (_rotulo, q) => {
      for (const achado of achar(textos, q)) {
        const pilha = superficies(achado.pais, false).map((c) => c.token + (c.alfa ? ` ${c.alfa}` : ''));
        const onde = `${achado.texto}: ${corDe(achado)} sobre ${pilha.join(' + ') || 'a aurora nua'}`;
        expect(pior(t, achado, fundos(t)), onde).toBeGreaterThanOrEqual(4.5);
      }
    });
  });
}

const comProvedores = (conteudo: ReactElement, url = '/') => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(metadataKey('c1'), null);
  return (
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter initialEntries={[url]}>{conteudo}</MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
};

// ── as telas ─────────────────────────────────────────────────────
const corte = (id: string, numero: number, status: string) =>
  ({
    id,
    projeto_id: 'p1',
    numero,
    status,
    titulo_proposto: `Corte de número ${numero}`,
    inicio_seg: numero * 1000,
    fim_seg: numero * 1000 + 620,
    inicio_hms: `0${numero}:00:00`,
    fim_hms: `0${numero}:10:20`,
    is_fire: numero === 2,
    is_leitura: false,
    score: { hook: 8, flow: 7, value: 7 },
  }) as unknown as Corte;

describe('D-1232 · Metadados · o estado vazio', () => {
  const vazio = textosDo(comProvedores(<MetadataCard projetoId="p1" cut={corte('c1', 1, 'aprovado')} />));

  conferir(vazio, [/^Metadados ainda/, /^Comece pela/, 'Gerar metadados', 'Manual']);
});

const etapa = (id: EtapaDaTrilha['id'], texto: string, extra: Partial<EtapaDaTrilha> = {}): EtapaDaTrilha => ({
  id,
  texto,
  contagem: `${texto.length} de 9`,
  feita: false,
  agora: false,
  to: '/',
  ...extra,
});

describe('D-1232 · a linha do topo', () => {
  const nada = () => {};
  const acoes = acoesDoWorkspace({
    youtubeUrl: 'https://youtu.be/x',
    temCortes: true,
    abrindoPasta: false,
    refazendoTranscricao: false,
    novoCorte: nada,
    reanalisar: nada,
    refazerTranscricao: nada,
    auditar: nada,
    abrirPasta: nada,
  });
  const etapas = [
    etapa('baixado', 'Baixado', { feita: true }),
    etapa('cortes', 'Cortes', { agora: true, contagem: '3 de 4' }),
    etapa('pos', 'Pós'),
    etapa('metadados', 'Metadados', { doCorte: 'falta capa' }),
  ];
  const linha = (compacto: boolean) =>
    textosDo(
      comProvedores(
        <LinhaDoTopo
          trilha={[{ texto: 'Biblioteca', to: '/' }, { texto: 'Live' }]}
          etapas={<TrilhaDeEtapas etapas={etapas} />}
          atual={{ num: '7', titulo: 'O corte em foco' }}
          seletorCompacto={compacto}
          cabecalho={{ acoes }}
        />,
      ),
    );

  describe('o seletor que abre a lista', () => {
    conferir(linha(false), ['#7', 'O corte em foco']);
  });

  describe('o seletor compacto (a lista está na coluna)', () => {
    conferir(linha(true), ['#7', 'O corte em foco']);
  });

  describe('a trilha: os nomes, as contagens e os números', () => {
    conferir(linha(false), ['Baixado', 'Cortes', 'Pós', 'Metadados', '3 de 4', 'falta capa', /^\d de 9$/, /^[34]$/]);
  });

  describe('as ações da tela', () => {
    conferir(linha(false), ['Ver no YouTube', 'Novo corte', 'Mais']);
  });

  describe.each([
    ['pendente', { total: 4, liberado: false, resumo: '0/4 prontos' }],
    ['liberado', { total: 4, liberado: true, resumo: 'tudo pronto' }],
    ['sem nada', { total: 0, liberado: false, resumo: 'nada a publicar' }],
  ])('o chip de estado: %s', (_nome, prontidao) => {
    const chip = chipDaProntidao(prontidao);
    conferir(textosDo(<ChipDeEstado estado={chip} comTexto />), [chip.texto]);
  });
});

/** Um corte em cada estado da lista: proposto, aprovado, riscado, pronto e no ar. */
const LIVE = [
  corte('c1', 1, 'proposto'),
  corte('c2', 2, 'aprovado'),
  corte('c3', 3, 'rejeitado'),
  corte('c4', 4, 'processado'),
  corte('c5', 5, 'processado'),
];
const EXPORTADOS = [
  { corte_id: 'c4', numero: 4, titulo: 'Corte de número 4', pronto_publicar: true },
  { corte_id: 'c5', numero: 5, titulo: 'Corte de número 5', youtube_url_publicado: 'https://youtu.be/y' },
];

function lista(url: string, marcados: string[] = []): Texto[] {
  h.cortes = LIVE;
  h.exportados = EXPORTADOS;
  h.marcados = marcados;
  return textosDo(
    comProvedores(
      <Routes>
        <Route path="/projetos/:id" element={<WorkspaceProjetoPage />} />
      </Routes>,
      url,
    ),
  );
}

/** Os textos dentro das linhas (`<article>`), pela classe que só elas têm. */
const dasLinhas = (textos: Texto[]) => textos.filter((t) => t.pais.some((p) => p.classes.includes('grid-cols-subgrid')));

/** Tudo o que cada linha escreve, sem repetir. */
const escritos = (textos: Texto[]) => [...new Set(dasLinhas(textos).map((t) => t.texto))];

describe('D-1232 · Cortes da live · o título da lista', () => {
  conferir(lista('/projetos/p1'), ['Cortes']);
});

const TODOS = LIVE.map((c) => c.id);

describe.each([
  ['em repouso e pairando', '/projetos/p1'],
  ['com a linha do corte 2 aberta', '/projetos/p1?corte=c2'],
  ['com a linha do corte riscado aberta', '/projetos/p1?corte=c3'],
  ['com a linha pronta aberta', '/projetos/p1?corte=c4'],
  ['com a linha no ar aberta', '/projetos/p1?corte=c5'],
  ['marcadas pela caixinha', '/projetos/p1', TODOS],
  ['marcadas, uma delas também aberta', '/projetos/p1?corte=c2', TODOS],
])('D-1232 · Cortes da live · as linhas %s', (_nome, url, marcados: string[] = []) => {
  const linhas = dasLinhas(lista(url, marcados));

  it('o teste desenha as linhas marcadas que o caso pede', () => {
    const pintadas = new Set(lista(url, marcados).flatMap((t) => t.pais.filter((p) => p.classes.includes('bg-iris-suave'))).map((p) => p.classes));
    expect(pintadas.size > 0).toBe(marcados.length > 0);
  });

  it('o teste acha o que a medida no pixel reprovou, nos cinco estados', () => {
    const textos = escritos(lista(url, marcados));
    for (const esperado of ['1', '01:00:00 → 01:10:20', 'Proposto', 'Aprovado', 'Riscado', 'Pronto', 'No ar'])
      expect(textos).toContain(esperado);
    expect(textos.some((t) => /de 8/.test(t))).toBe(true);
    expect(textos).toContain('Shorts deste corte');
  });

  conferir(linhas, escritos(lista(url, marcados)));
});

// O passe com janela alta achou mais um: com um corte aberto, o mapa escreve o estado dele
// num `Selo`. O teste da D-1206 media o nome e os horários desse corte, mas não o selo.
describe.each([
  ['c1', 'Proposto'],
  ['c2', 'Aprovado'],
  ['c3', 'Riscado'],
  ['c4', 'Pronto'],
])('D-1232 · Cortes da live · o selo do corte %s no mapa (%s)', (id, rotulo) => {
  const noMapa = lista(`/projetos/p1?corte=${id}`).filter((t) => t.pais.some((p) => p.classes.includes('cc-fio')));
  conferir(noMapa, [rotulo]);
});

// ── fora da aurora ───────────────────────────────────────────────
describe('D-1232 · a tecla "↵" dentro da primária', () => {
  const html = renderToStaticMarkup(
    <ActionBar barra={{ primario: { texto: 'Publicar 3 cortes', icone: 'rocket', onClick: () => {} } }} />,
  );
  const classes = /<kbd class="([^"]*)">↵<\/kbd>/.exec(html)![1].split(/\s+/);

  /** A regra `.ap kbd` tem mais peso que uma classe utilitária: só vence o que leva `!`. */
  const daCasca = (propriedade: string) =>
    new RegExp(`\\.ap kbd \\{[^}]*?\\n\\s*${propriedade}:\\s*var\\(--cc-([\\w-]+)\\)`).exec(indexCss)![1];

  describe.each(Object.entries(TEMAS))('tema %s', (_nome, t) => {
    it.each(['feixe-a', 'feixe-b', 'feixe-c'])('lê-se sobre a parada %s do feixe', (parada) => {
      const feixe = t.cor(parada).slice(0, 3) as Rgb;
      const cor = classes.includes('!text-[inherit]') ? 'sobre-feixe' : daCasca('color');
      const fundo = classes.includes('!bg-transparent') ? feixe : sobre(t.cor(daCasca('background')), feixe);
      expect(contraste(sobre(t.cor(cor), fundo), fundo), `${cor} sobre o feixe`).toBeGreaterThanOrEqual(4.5);
    });
  });
});

describe('D-1232 · Biblioteca · "etapas da live"', () => {
  const projeto = { id: 'p1', titulo_live: 'Live', youtube_url: '', status: 'analisado', duracao_segundos: 3600 };
  const cartao = textosDo(
    <CartaoContinue projeto={projeto as Projeto} passo={{ texto: 'Revisar', to: '/' }} cortes={[]} ir={() => {}} />,
  );

  conferir(cartao, ['etapas da live'], fundosDosHalos);
});
