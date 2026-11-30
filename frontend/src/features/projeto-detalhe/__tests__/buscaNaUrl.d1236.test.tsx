import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Busca } from '@/components/ui/busca';
import { abrirTela, dosTipo, type Props } from '@/features/editor/__tests__/telaSemDom';
import type { Corte } from '@/types/models';
import { CorteLinhaAp } from '../CorteLinhaAp';
import { SeloNoAr } from '../SeloNoAr';
import { useFocoDaLinhaNaUrl } from '../useFocoDaLinhaNaUrl';

// D-1236 (DIRECAO §8.2) · A busca da lista de Cortes da live mora em `?busca=`. E a regra que
// isso obriga no foco da linha (`?corte=`, D-1051): cada letra troca a URL, e URL que a
// própria tela escreveu não é "chegada". Se a linha pegasse o foco no meio da digitação, a
// letra seguinte cairia nela, e "A" desfaz a aprovação sem confirmar.

const h = vi.hoisted(() => ({
  cortes: [] as unknown[],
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
  useProjeto: () => ({
    data: { id: 'p1', status: 'analisado', arquivos_limpos: false, titulo_live: 'Live', duracao_segundos: 3600 },
    refetch: vi.fn(),
  }),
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

const corte = (id: string, numero: number, titulo_proposto: string) =>
  ({ id, numero, titulo_proposto, status: 'proposto', inicio_seg: numero * 600, fim_seg: numero * 600 + 300 }) as unknown as Corte;
h.cortes = [corte('c1', 1, 'O tema do ano'), corte('c2', 2, 'O calendário do canal'), corte('c3', 3, 'Pauta quente')];

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function abrir(entrada: Parameters<typeof abrirTela>[0], antes: string[] = []) {
  const tela = await abrirTela(entrada, () => WorkspaceProjetoPage(), { caminho: '/projetos/:id', antes });
  limpar = tela.limpar;
  const aBusca = () => dosTipo(tela.arvore(), Busca)[0].props as Props & { value: string; aoMudar: (t: string) => void };
  return {
    ...tela,
    campo: () => aBusca().value,
    digitar: (texto: string) => tela.fazer(() => aBusca().aoMudar(texto)),
    linhas: () => dosTipo(tela.arvore(), CorteLinhaAp).map((e) => (e.props.status as { corte_id: string }).corte_id),
  };
}

describe('D-1236 · a busca dos Cortes da live na URL', () => {
  it('o link colado (ou a página recarregada) abre com o campo cheio e a lista já recortada', async () => {
    const tela = await abrir('/projetos/p1?busca=calend%C3%A1rio');
    expect(tela.campo()).toBe('calendário');
    expect(tela.linhas()).toEqual(['c2']);
  });

  it('digitar grava na URL e filtra; apagar tira o parâmetro, sem tocar no resto', async () => {
    const tela = await abrir('/projetos/p1?corte=c1');
    await tela.digitar('pauta');
    expect(tela.url()).toBe('/projetos/p1?corte=c1&busca=pauta');
    expect(tela.linhas()).toEqual(['c3']);

    await tela.digitar('');
    expect(tela.url()).toBe('/projetos/p1?corte=c1');
    expect(tela.linhas()).toEqual(['c1', 'c2', 'c3']);
  });

  it('o voltar do navegador sai da live (não desfaz letra por letra), e o avançar traz a busca', async () => {
    const tela = await abrir('/projetos/p1', ['/projetos']);
    await tela.digitar('p');
    await tela.digitar('pa');
    await tela.digitar('pau');

    await tela.ir(-1);
    expect(tela.url()).toBe('/projetos');
    await tela.ir(1);
    expect(tela.url()).toBe('/projetos/p1?busca=pau');
    expect(tela.campo()).toBe('pau');
  });

  it('sair da live para outra tela e voltar traz a busca de volta', async () => {
    const tela = await abrir('/projetos/p1');
    await tela.digitar('tema');
    await tela.ir('/shorts');
    await tela.ir(-1);
    expect(tela.campo()).toBe('tema');
    expect(tela.linhas()).toEqual(['c1']);
  });

  it('busca e "No ar" convivem na URL, e tirar o "No ar" não apaga a busca', async () => {
    const tela = await abrir('/projetos/p1?filtro=no-ar');
    await tela.digitar('tema');
    const selo = dosTipo(tela.arvore(), SeloNoAr)[0].props as Props & { onTirar: () => void };
    await tela.fazer(() => selo.onTirar());
    expect(tela.url()).toBe('/projetos/p1?busca=tema');
    expect(tela.linhas()).toEqual(['c1']);
  });
});

describe('D-1236 · o foco da linha por ?corte= com a busca na URL', () => {
  /** A tela e uma linha (c2) com o `useFocoDaLinhaNaUrl` de verdade, que só existe quando a
   *  busca a deixa na lista, como na tela. */
  async function comLinha(entrada: Parameters<typeof abrirTela>[0]) {
    const linha = { scrollIntoView: vi.fn(), focus: vi.fn() };
    const painel = { naLista: false, digitar: (_t: string) => undefined as void, tirarNoAr: undefined as undefined | (() => void) };
    function Linha() {
      const ref = useFocoDaLinhaNaUrl('c2');
      ref.current = linha as unknown as HTMLElement;
      return null;
    }
    const { useWorkspaceProjeto } = await import('../useWorkspaceProjeto');
    const { createElement, Fragment } = await import('react');
    function Sonda(): ReactNode {
      const estado = useWorkspaceProjeto();
      painel.naLista = estado.linhas.some((l) => l.status.corte_id === 'c2');
      painel.digitar = estado.setBusca;
      painel.tirarNoAr = estado.tirarFiltroNoAr;
      return painel.naLista ? createElement(Linha) : createElement(Fragment);
    }
    // Aqui a árvore tem filho (a linha): a sonda é montada como elemento, não chamada.
    const { createMemoryRouter, RouterProvider } = await import('react-router-dom');
    const { assentar, montar } = await import('@/features/editor/__tests__/domMinimo');
    const roteador = createMemoryRouter([{ path: '/projetos/:id', element: createElement(Sonda) }], {
      initialEntries: [entrada],
    });
    ({ limpar } = montar(createElement(RouterProvider, { router: roteador })));
    await assentar();
    const fazer = async (gesto: () => unknown) => {
      await gesto();
      await assentar();
    };
    return {
      linha,
      painel,
      digitar: (t: string) => fazer(() => painel.digitar(t)),
      tirarNoAr: () => fazer(() => painel.tirarNoAr?.()),
    };
  }

  it('a chegada leva o foco uma vez; digitar na busca não o toma de volta', async () => {
    const tela = await comLinha({ pathname: '/projetos/p1', search: '?corte=c2', key: 'chegada-a' });
    expect(tela.linha.focus).toHaveBeenCalledTimes(1);

    await tela.digitar('c');
    await tela.digitar('ca');
    expect(tela.painel.naLista).toBe(true);
    expect(tela.linha.focus).toHaveBeenCalledTimes(1);
    expect(tela.linha.scrollIntoView).toHaveBeenCalledTimes(1);
  });

  it('link colado com a busca escondendo a linha: ela aparece ao apagar e NÃO toma o foco', async () => {
    const tela = await comLinha({ pathname: '/projetos/p1', search: '?corte=c2&busca=pauta', key: 'chegada-b' });
    expect(tela.painel.naLista).toBe(false);

    await tela.digitar('');
    expect(tela.painel.naLista).toBe(true);
    expect(tela.linha.focus).not.toHaveBeenCalled();
    expect(tela.linha.scrollIntoView).not.toHaveBeenCalled();
  });

  it('tirar o "No ar" também é escrita da tela: a linha não toma o foco', async () => {
    const tela = await comLinha({ pathname: '/projetos/p1', search: '?corte=c2&filtro=no-ar', key: 'chegada-c' });
    expect(tela.painel.naLista).toBe(false);

    await tela.tirarNoAr();
    expect(tela.painel.naLista).toBe(true);
    expect(tela.linha.focus).not.toHaveBeenCalled();
  });
});
