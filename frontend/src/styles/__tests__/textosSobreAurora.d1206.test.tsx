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
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Corte } from '@/types/models';
import { ContextColumn } from '@/upgrade/ContextColumn';
import { descrever, pior, TEMAS, textosDo, type Texto } from './pilhaSobreAurora';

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

// D-1233: o modelo de pilha mora em `pilhaSobreAurora.ts`, que reprova a classe que não conhece
// (opacidade num pai, cor arbitrária, estado que não mede) em vez de pulá-la.

function achar(textos: Texto[], quem: string | RegExp): Texto[] {
  const achados = textos.filter((t) => (typeof quem === 'string' ? t.texto === quem : quem.test(t.texto)));
  if (!achados.length) throw new Error(`texto não achado no HTML: ${quem}`);
  return achados;
}

function conferir(textos: Texto[], quem: (string | RegExp)[]) {
  describe.each(Object.entries(TEMAS))('tema %s', (_nome, t) => {
    it.each(quem.map((q) => [String(q), q] as const))('%s passa 4,5:1 com qualquer capa', (_rotulo, q) => {
      for (const achado of achar(textos, q)) {
        expect(pior(t, achado), descrever(achado)).toBeGreaterThanOrEqual(4.5);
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
          <MemoryRouter initialEntries={[`${url}${url.includes('?') ? '&' : '?'}riscados=visiveis`]}>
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
