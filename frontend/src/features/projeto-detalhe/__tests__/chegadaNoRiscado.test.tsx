import { afterEach, describe, expect, it, vi } from 'vitest';
import { createElement } from 'react';
import { abrirTela, dosTipo } from '@/features/editor/__tests__/telaSemDom';
import { linhaDoCortePath } from '@/features/post-production/postProductionNavigation';
import { useParametrosDaUrl } from '@/shared/url/useParametrosDaUrl';
import type { Corte, StatusCorte } from '@/types/models';
import { BotaoDosRiscados, type RiscadosDaTela } from '../BotaoDosRiscados';
import { CorteLinhaAp } from '../CorteLinhaAp';
import { useFocoDaLinhaNaUrl } from '../useFocoDaLinhaNaUrl';

// A migalha "Corte #N" do Fire abre a live por `?corte=`. O Fire de um corte riscado segue nos
// Shorts, e com o riscado fora da lista o link caía numa tela sem o corte (D-1051).

const h = vi.hoisted(() => ({
  cortes: undefined as unknown[] | undefined,
  mutacao: () => ({ mutate: () => undefined, isPending: false }),
}));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
vi.mock('@/upgrade/medidas', async (original) => ({
  ...(await original<typeof import('@/upgrade/medidas')>()),
  useJanelaMin: () => false,
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: { id: 'p1', status: 'analisado', titulo_live: 'Live', duracao_segundos: 3600 }, refetch: vi.fn() }),
  useExportStatus: () => ({ data: { cortes: [] }, refetch: vi.fn() }),
  useProjetoProgressoWS: () => ({}),
  useAbrirPastaProjeto: h.mutacao,
  useRefazerTranscricao: h.mutacao,
  useAnalisarDesviosTodos: () => ({ disparar: vi.fn(), disparado: false }),
  useUploadYouTube: h.mutacao,
  useMarcarPublicadoYouTube: h.mutacao,
  useLiberarPublicacao: h.mutacao,
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCortesProjeto: () => ({ data: h.cortes, isError: false, error: null, refetch: vi.fn() }),
  useReordenarCortes: h.mutacao,
}));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('@/features/diarizacao/useDiarizacao', () => ({ useAnaliseClaudeEmAndamento: () => false }));
vi.mock('@/hooks/useWarmupWaveforms', () => ({ useWarmupWaveforms: () => undefined }));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));

const { default: WorkspaceProjetoPage } = await import('../WorkspaceProjetoPage');

const corte = (id: string, numero: number, status: StatusCorte, extra: Partial<Corte> = {}) =>
  ({ id, numero, titulo_proposto: id, status, is_fire: true, inicio_seg: numero * 600, fim_seg: numero * 600 + 300, ...extra }) as unknown as Corte;
const LIVE = () => [corte('c1', 1, 'aprovado'), corte('c2', 2, 'rejeitado'), corte('c3', 3, 'rejeitado')];

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

let chegadas = 0;
async function chegar(cortes: Corte[] | undefined, url: string) {
  h.cortes = cortes;
  chegadas += 1;
  const [pathname, search] = url.split('?');
  let gravar: ReturnType<typeof useParametrosDaUrl>[1];
  const tela = await abrirTela(
    { pathname, search: `?${search}`, key: `chegada-${chegadas}` },
    () => {
      [, gravar] = useParametrosDaUrl();
      return WorkspaceProjetoPage();
    },
    { caminho: '/projetos/:id', antes: ['/shorts/f1'] },
  );
  limpar = tela.limpar;
  return {
    ...tela,
    linhas: () => dosTipo(tela.arvore(), CorteLinhaAp).map((l) => (l.props.status as { corte_id: string }).corte_id),
    alternar: () => tela.fazer(() => (dosTipo(tela.arvore(), BotaoDosRiscados)[0].props as unknown as RiscadosDaTela).alternar()),
    redesenhar: () => tela.fazer(() => gravar({ nada: String(Math.random()) }, { semNovaChegada: true })),
  };
}

describe('chegar à live pelo link de um corte riscado', () => {
  it('a migalha do Fire mostra os riscados, e o voltar leva ao Fire', async () => {
    const tela = await chegar(LIVE(), linhaDoCortePath('p1', 'c2'));
    expect(tela.linhas()).toEqual(['c1', 'c2', 'c3']);
    expect(tela.url()).toBe('/projetos/p1?corte=c2&riscados=visiveis');
    await tela.ir(-1);
    expect(tela.url()).toBe('/shorts/f1');
  });

  it('a linha pedida recebe o foco quando aparece', async () => {
    await chegar(LIVE(), linhaDoCortePath('p1', 'c2'));
    await limpar();
    const linha = { focus: vi.fn(), scrollIntoView: vi.fn() } as unknown as HTMLElement;
    const { limpar: tirar } = await abrirTela('/projetos/p1', () => {
      const ref = useFocoDaLinhaNaUrl('c2');
      ref.current = linha;
      Object.assign(document, { body: null });
      return createElement('i');
    });
    limpar = tirar;
    expect(linha.focus).toHaveBeenCalledOnce();
  });

  it('ocultar depois da chegada vale: a tela não os traz de volta', async () => {
    const tela = await chegar(LIVE(), linhaDoCortePath('p1', 'c2'));
    await tela.alternar();
    expect(tela.linhas()).toEqual(['c1']);
  });

  it('riscar o corte por onde se chegou não traz os outros riscados', async () => {
    const tela = await chegar(LIVE(), linhaDoCortePath('p1', 'c1'));
    expect(tela.linhas()).toEqual(['c1']);
    h.cortes = [corte('c1', 1, 'rejeitado'), ...LIVE().slice(1)];
    // Volta à mesma chegada, sem a marca da tela: ela já foi conferida.
    await tela.redesenhar();
    await tela.ir(-1);
    expect(tela.url()).toBe('/projetos/p1?corte=c1');
    expect(tela.linhas()).toEqual([]);
  });

  it('a lista que chega depois da tela ainda conta como a mesma chegada', async () => {
    const tela = await chegar(undefined, linhaDoCortePath('p1', 'c2'));
    expect(tela.url()).toBe('/projetos/p1?corte=c2');
    h.cortes = LIVE();
    // O TanStack redesenha a tela quando a consulta volta; aqui quem redesenha é a mesma chegada.
    await tela.ir(-1);
    await tela.ir(1);
    expect(tela.linhas()).toEqual(['c1', 'c2', 'c3']);
  });

  it('corte vivo, de outra live ou rejeitado que está no YouTube: os riscados seguem ocultos', async () => {
    const noAr = corte('c4', 4, 'rejeitado', { youtube_url_publicado: 'https://youtu.be/x' });
    for (const [alvo, vistos] of [['c1', ['c1', 'c4']], ['outro', ['c1', 'c4']], ['c4', ['c1', 'c4']]] as const) {
      const tela = await chegar([...LIVE(), noAr], linhaDoCortePath('p1', alvo));
      expect(tela.linhas()).toEqual(vistos);
      await limpar();
    }
  });
});
