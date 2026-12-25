import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { abrirTela, dosTipo } from '@/features/editor/__tests__/telaSemDom';
import { PublicarMassaModal } from '@/features/projeto-detalhe/PublicarMassaModal';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { ChromeBarra } from '@/upgrade/UpgradeChrome';

// "Publicar 1 corte" na Revisão levava à tela da live, sem abrir nada: o operador tinha de achar
// o mesmo botão outra vez. Agora abre ali o lote do YouTube, o mesmo modal da live e de Metadados.
// Publicar é público e sem volta: o botão da Revisão só abre, e é o do modal que envia.

const h = vi.hoisted(() => ({ exportados: [] as unknown[], enviar: vi.fn() }));
const corte = {
  id: 'c1', projeto_id: 'p1', numero: 1, titulo_proposto: 'Corte 1', inicio_seg: 0, fim_seg: 10,
  desvios: [], status: 'aprovado', is_pos_producao: 0,
};
vi.mock('@/features/publicacao/api', () => ({ publicacaoApi: { bulkYoutube: h.enviar, uploadYouTube: h.enviar } }));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('@tanstack/react-query', async (original) => ({
  ...(await original<typeof import('@tanstack/react-query')>()),
  useQuery: () => ({ data: undefined }),
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: { titulo_live: 'Live' } }),
  useExportStatus: () => ({ data: { cortes: h.exportados }, refetch: vi.fn() }),
  useAbrirPasta: () => ({ mutate: vi.fn() }),
  exportStatusKey: () => [],
}));
vi.mock('@/features/editor/useRender', () => ({ useRenderFinal: vi.fn() }));
vi.mock('@/features/editor/useCortes', () => ({
  useCorte: () => ({ data: corte }),
  useCortesProjeto: () => ({ data: [corte] }),
  useAtualizarCorte: () => ({ mutate: vi.fn(), isPending: false }),
  useToggleFire: () => ({ mutate: vi.fn(), isPending: false }),
}));

const { FinalReviewPage } = await import('../FinalReviewPage');
const { PublicarDaRevisao } = await import('../PublicarDaRevisao');
const { BancadaChrome } = await import('@/features/editor/BancadaChrome');

const exportado = (n: number, campos = {}) => ({
  ...statusExportPendente({ corte_id: `c${n}`, numero: n, titulo: `Corte ${n}` }),
  pronto_publicar: true,
  ...campos,
});

let tela: Awaited<ReturnType<typeof abrirTela>>;
beforeEach(async () => {
  h.enviar.mockClear();
  h.exportados = [
    exportado(1),
    exportado(2, { pronto_publicar: false }),
    exportado(3, { youtube_url_publicado: 'https://youtu.be/x' }),
  ];
  tela = await abrirTela('/projetos/p1/final-review?corte=c1', FinalReviewPage, { caminho: '/projetos/:id/final-review' });
});
afterEach(() => tela.limpar());

const lote = () => dosTipo(tela.arvore(), PublicarDaRevisao)[0].props as unknown as Parameters<typeof PublicarDaRevisao>[0];
const botao = () => (dosTipo(tela.arvore(), BancadaChrome)[0].props.barra as ChromeBarra).primario;

describe('"Publicar N cortes" na Revisão', () => {
  it('abre o lote sem sair da tela, e fechar volta à Revisão', async () => {
    expect(lote().open).toBe(false);
    await tela.fazer(() => botao().onClick?.());
    expect(lote().open).toBe(true);
    expect(tela.url()).toBe('/projetos/p1/final-review?corte=c1');

    await tela.fazer(() => lote().onClose());
    expect(lote().open).toBe(false);
  });

  it('um clique só não publica nada', async () => {
    await tela.fazer(() => botao().onClick?.());
    expect(h.enviar).not.toHaveBeenCalled();
  });

  it('é o mesmo modal da live, com os cortes que o botão conta', async () => {
    const [props, texto] = [lote(), botao().texto];
    await tela.limpar();
    tela = await abrirTela('/', () => PublicarDaRevisao(props));
    const modal = dosTipo(tela.arvore(), PublicarMassaModal)[0].props as unknown as Parameters<typeof PublicarMassaModal>[0];
    expect(modal.cortesProntos.map((c) => c.corte_id)).toEqual(['c1']);
    expect(texto).toBe('Publicar 1 corte');
  });
});
