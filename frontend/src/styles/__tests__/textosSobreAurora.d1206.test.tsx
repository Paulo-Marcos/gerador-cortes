// D-1206 (DIRECAO §8.1, "Sobre a aurora com qualquer capa"): as sobras da D-1196. Com
// capa branca no Escuro, a coluna de contexto (Metadados), o mapa da live, as dicas de
// atalho, o cabeçalho da tabela e o título grande ficavam abaixo do piso: `bg-vidro`
// (4,5% de branco) não segura a luz, e `fg-3` não passa nem sobre `painel` (3,4).
//
// Diferente do teste da D-1196, que lê as classes do próprio texto, aqui o texto herda a
// PILHA de superfícies dos pais, como na tela: o número do corte mora numa pílula, que
// mora na pista, que mora no cartão. Nada é número copiado: as cores e a força da aurora
// saem do `tokens.css`, e as superfícies saem do HTML que as telas desenham.
//
// Piso de 4,5:1 em tudo, inclusive no título: a metade fina dele (22 px, peso 300) não é
// "texto grande" para a WCAG, que pede 24 px sem negrito.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Corte } from '@/types/models';
import { ContextColumn } from '@/upgrade/ContextColumn';

const h = vi.hoisted(() => ({ cortes: [] as unknown[], duracao: 3600 }));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => {},
}));
const mutacao = () => ({ mutate: vi.fn(), isPending: false });
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({
    data: { id: 'p1', status: 'analisado', titulo_live: 'Planejamento de canal para o ano inteiro', duracao_segundos: h.duracao },
    refetch: vi.fn(),
  }),
  useExportStatus: () => ({ data: { cortes: [] }, refetch: vi.fn() }),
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
const css = readFileSync(resolve(__dirname, '../tokens.css'), 'utf-8');

type Rgb = [number, number, number];
type Rgba = [number, number, number, number];

function tema(seletor: string) {
  const i = css.indexOf(seletor);
  if (i < 0) throw new Error(`bloco ausente: ${seletor}`);
  const corpo = css.slice(css.indexOf('{', i) + 1, css.indexOf('}', i));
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

function fundosDaAurora(t: ReturnType<typeof tema>, capa: Rgb): Rgb[] {
  const bg = t.cor('bg').slice(0, 3) as Rgb;
  const comIris = sobre(t.cor('halo-iris'), bg);
  const bases = [bg, comIris, sobre(t.cor('halo-menta'), bg), sobre(t.cor('halo-menta'), comIris)];
  return bases.map((base) => sobre([...capa, t.numero('aurora-forca')], base));
}

// ── o HTML ───────────────────────────────────────────────────────
type Texto = { texto: string; pais: string[][] };

/** Cada texto do HTML com as classes de todos os pais, de fora para dentro. */
function textosDo(html: string): Texto[] {
  const achados: Texto[] = [];
  const pilha: string[][] = [];
  for (const m of html.replace(/<!-- -->/g, '').matchAll(/<(\/?)([a-zA-Z][\w-]*)([^>]*?)(\/?)>|([^<]+)/g)) {
    const [, fecha, tag, atributos, sozinho, solto] = m;
    if (solto !== undefined) {
      if (solto.trim()) achados.push({ texto: solto.trim(), pais: [...pilha] });
    } else if (fecha) pilha.pop();
    else if (!sozinho && !/^(img|input|br|hr|meta|link)$/.test(tag))
      pilha.push((/\sclass="([^"]*)"/.exec(atributos)?.[1] ?? '').split(/\s+/));
  }
  return achados;
}

const SUPERFICIE = /^bg-(painel-solido|painel|vidro-3|vidro-2|vidro|poco)$/;
const COR_DO_TEXTO = /^text-(fg-3|fg-2|fg)$/;

/** As superfícies de baixo para cima. `pairando`: o elemento com `hover:bg-*` troca a dele. */
function superficies(pais: string[][], pairando: boolean): string[] {
  return pais.flatMap((classes) => {
    const acha = (prefixo: string) =>
      classes.map((c) => (c.startsWith(prefixo) ? SUPERFICIE.exec(c.slice(prefixo.length))?.[1] : undefined)).find(Boolean);
    const nome = (pairando ? acha('hover:') : undefined) ?? acha('');
    return nome ? [nome] : [];
  });
}

/** A cor do pai mais próximo que declara uma. */
function corDe({ texto, pais }: Texto): string {
  for (const classes of [...pais].reverse()) {
    const cor = classes.map((c) => COR_DO_TEXTO.exec(c)?.[1]).find(Boolean);
    if (cor) return cor;
  }
  throw new Error(`texto sem cor declarada: ${texto}`);
}

/** O pior contraste do texto com qualquer capa, em repouso e pairando. */
function pior(t: ReturnType<typeof tema>, achado: Texto): number {
  const cor = corDe(achado);
  return Math.min(
    ...[false, true].flatMap((pairando) =>
      CAPAS.flatMap((capa) =>
        fundosDaAurora(t, capa).map((aurora) => {
          const fundo = superficies(achado.pais, pairando).reduce((f, nome) => sobre(t.cor(nome), f), aurora);
          return contraste(sobre(t.cor(cor), fundo), fundo);
        }),
      ),
    ),
  );
}

function achar(textos: Texto[], quem: string | RegExp): Texto[] {
  const achados = textos.filter((t) => (typeof quem === 'string' ? t.texto === quem : quem.test(t.texto)));
  if (!achados.length) throw new Error(`texto não achado no HTML: ${quem}`);
  return achados;
}

function conferir(textos: Texto[], quem: (string | RegExp)[]) {
  describe.each(Object.entries(TEMAS))('tema %s', (_nome, t) => {
    it.each(quem.map((q) => [String(q), q] as const))('%s passa 4,5:1 com qualquer capa', (_rotulo, q) => {
      for (const achado of achar(textos, q)) {
        const onde = `${achado.texto}: ${corDe(achado)} sobre ${superficies(achado.pais, false).join(' + ') || 'a aurora nua'}`;
        expect(pior(t, achado), onde).toBeGreaterThanOrEqual(4.5);
      }
    });
  });
}

// ── as telas ─────────────────────────────────────────────────────
const corte = (id: string, numero: number, status: string, inicio: number) =>
  ({
    id,
    numero,
    status,
    titulo_proposto: `Corte de número ${numero}`,
    inicio_seg: inicio,
    fim_seg: inicio + 600,
    inicio_hms: '00:00:00',
    fim_hms: '00:10:00',
    is_fire: numero === 2,
    score: { hook: 8, flow: 7, value: 7 },
  }) as unknown as Corte;

const LIVE = [corte('c1', 1, 'proposto', 0), corte('c2', 2, 'aprovado', 1200), corte('c3', 3, 'rejeitado', 2400)];

function tela(url: string, duracao = 3600): Texto[] {
  h.cortes = LIVE;
  h.duracao = duracao;
  return textosDo(
    renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter initialEntries={[url]}>
            <Routes>
              <Route path="/projetos/:id" element={<WorkspaceProjetoPage />} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    ),
  );
}

/** Os textos dentro do primeiro elemento que tem a classe. */
const dentroDe = (textos: Texto[], classe: string) => textos.filter((t) => t.pais.some((p) => p.includes(classe)));

describe('D-1206 · Cortes da live · o título grande', () => {
  conferir(tela('/projetos/p1'), ['Planejamento de canal', 'para o ano inteiro']);
});

describe('D-1206 · Cortes da live · as dicas de atalho', () => {
  conferir(tela('/projetos/p1'), [/aprova ou devolve/, /^risca/, /^anda/, 'por quê', /^[ARJKW]$/]);
});

describe('D-1206 · Cortes da live · o cabeçalho da tabela', () => {
  // `h-7` é a linha do cabeçalho da `Lista`.
  conferir(dentroDe(tela('/projetos/p1'), 'h-7'), ['nº', 'Corte', 'Duração', 'Estado']);
});

describe('D-1206 · Cortes da live · os textos do mapa', () => {
  // Sem corte aberto: os números das pílulas, inclusive o do riscado (o 3).
  conferir(tela('/projetos/p1'), [
    'Mapa da live',
    /da live virou corte/,
    /cortes · nenhum pronto/,
    /vira short/,
    /^\d:\d\d:\d\d$|^\d{1,2}:\d\d$/,
  ]);

  describe('os números nas pílulas', () => {
    const numeros = tela('/projetos/p1').filter((t) => /^[123]$/.test(t.texto) && t.pais.some((p) => p.includes('bg-poco')));
    it('o teste acha os três', () => expect(numeros.map((n) => n.texto)).toEqual(['1', '2', '3']));
    conferir(numeros, [/^[123]$/]);
  });

  describe('o corte aberto, em palavras', () => {
    conferir(tela('/projetos/p1?corte=c2'), [/^Corte 2 · Corte de número 2$/, /^\d{1,2}:\d\d(:\d\d)?–/]);
  });

  describe('a live sem duração conhecida', () => {
    conferir(tela('/projetos/p1', 0), [/^A duração da live não é conhecida/]);
  });
});

describe('D-1206 · Metadados · a coluna de contexto', () => {
  const coluna = textosDo(
    renderToStaticMarkup(
      <ContextColumn
        lista={{
          cabecalho: { titulo: 'Nome da live', sub: '3 cortes · 0 prontos' },
          titulo: 'Cortes aprovados',
          resumo: '0 de 3 prontos',
          itens: [
            { id: 'a', titulo: 'Corte aberto', legenda: '#1 · 00:05:20', dot: 'red', ativo: true },
            { id: 'b', titulo: 'Outro corte', legenda: '#2 · 00:25:00', dur: '13:10', dot: 'red' },
          ],
        }}
      />,
    ),
  );

  conferir(coluna, ['Nome da live', '3 cortes · 0 prontos', 'Cortes aprovados', '0 de 3 prontos']);

  describe('a linha do corte aberto (soma `vidro-2` ao painel)', () => {
    conferir(coluna, ['Corte aberto', '#1 · 00:05:20']);
  });

  describe('as outras linhas', () => {
    conferir(coluna, ['Outro corte', '#2 · 00:25:00 · 13:10']);
  });
});
