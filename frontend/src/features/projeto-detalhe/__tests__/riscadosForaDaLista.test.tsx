import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Busca } from '@/components/ui/busca';
import { EstadoVazio } from '@/components/ui/estado-vazio';
import { abrirTela, dosTipo } from '@/features/editor/__tests__/telaSemDom';
import type { Corte, StatusCorte } from '@/types/models';
import type { Chrome } from '@/upgrade/UpgradeChrome';
import { BotaoDosRiscados, type RiscadosDaTela } from '../BotaoDosRiscados';
import { CorteLinhaAp } from '../CorteLinhaAp';
import { ListaVazia } from '../FalhaDosCortes';
import { moverEntreAsVisiveis, separarOsRiscados } from '../cortesDoWorkspace';
import { MapaDosCortes } from '../MapaDosCortes';
import { LoteDaSelecao } from '../PartesDaTela';

// O riscado (`rejeitado`) sai da lista e do mapa de Cortes da live por padrão, e um botão diz
// quantos são e os traz de volta. Aqui roda a tela de verdade, com o hook e a URL de verdade.

const h = vi.hoisted(() => ({
  cortes: [] as unknown[],
  exportados: [] as unknown[],
  reordenar: vi.fn(),
  aprovar: vi.fn((_id: string) => Promise.resolve({})),
  chrome: undefined as unknown,
  mutacao: () => ({ mutate: () => undefined, isPending: false }),
}));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: unknown) => {
    h.chrome = chrome;
  },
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
  useExportStatus: () => ({ data: { cortes: h.exportados }, refetch: vi.fn() }),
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
  useReordenarCortes: () => ({ mutate: h.reordenar, isPending: false }),
}));
vi.mock('@/features/editor/api/cortes', async (original) => {
  const real = await original<typeof import('@/features/editor/api/cortes')>();
  return { ...real, cortesApi: { ...real.cortesApi, aprovarCorte: h.aprovar } };
});
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('@/features/diarizacao/useDiarizacao', () => ({ useAnaliseClaudeEmAndamento: () => false }));
vi.mock('@/hooks/useWarmupWaveforms', () => ({ useWarmupWaveforms: () => undefined }));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));

const { default: WorkspaceProjetoPage } = await import('../WorkspaceProjetoPage');

const corte = (id: string, numero: number, status: StatusCorte, titulo_proposto = id, extra: Partial<Corte> = {}) =>
  ({
    id, numero, titulo_proposto, status, is_fire: false,
    inicio_seg: numero * 600, fim_seg: numero * 600 + 300, ...extra,
  }) as unknown as Corte;

const LIVE = () => [
  corte('c1', 1, 'proposto', 'Pauta quente'),
  corte('c2', 2, 'rejeitado', 'Recado do patrocinador', { is_fire: true }),
  corte('c3', 3, 'aprovado', 'O calendário'),
  corte('c4', 4, 'rejeitado', 'Pauta fria'),
];

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
  vi.clearAllMocks();
  h.exportados = [];
});

type Linha = {
  status: { corte_id: string };
  podeSubir: boolean;
  podeDescer: boolean;
  onMover: (delta: -1 | 1) => void;
  onAlternarSelecao: () => void;
};

async function abrir(cortes: Corte[], url = '/projetos/p1', antes: string[] = []) {
  h.cortes = cortes;
  const tela = await abrirTela(url, () => WorkspaceProjetoPage(), { caminho: '/projetos/:id', antes });
  limpar = tela.limpar;
  const props = <T,>(tipo: unknown) => dosTipo(tela.arvore(), tipo).map((e) => e.props as unknown as T);
  const linha = (id: string) => props<Linha>(CorteLinhaAp).find((l) => l.status.corte_id === id)!;
  return {
    ...tela,
    props,
    linha,
    linhas: () => props<Linha>(CorteLinhaAp).map((l) => l.status.corte_id),
    noMapa: () => props<{ cortes: { id: string }[] }>(MapaDosCortes)[0].cortes.map((c) => c.id),
    botao: () => renderToStaticMarkup(<BotaoDosRiscados {...props<RiscadosDaTela>(BotaoDosRiscados)[0]} />),
    alternar: () => tela.fazer(() => props<RiscadosDaTela>(BotaoDosRiscados)[0].alternar()),
    buscar: (texto: string) => tela.fazer(() => props<{ aoMudar: (t: string) => void }>(Busca)[0].aoMudar(texto)),
    vazia: () => props<Parameters<typeof ListaVazia>[0]>(ListaVazia)[0],
  };
}

describe('os riscados ficam fora de Cortes da live por padrão', () => {
  it('nem a lista nem o mapa os mostram, e o botão diz quantos são', async () => {
    const tela = await abrir(LIVE());
    expect(tela.linhas()).toEqual(['c1', 'c3']);
    expect(tela.noMapa()).toEqual(['c1', 'c3']);
    expect(tela.botao()).toContain('Mostrar 2 riscados');
  });

  it('o botão os traz para a lista e o mapa, na ordem da live, e os leva de volta', async () => {
    const tela = await abrir(LIVE(), '/projetos/p1?corte=c1');
    await tela.alternar();
    expect(tela.url()).toBe('/projetos/p1?corte=c1&riscados=visiveis');
    expect(tela.linhas()).toEqual(['c1', 'c2', 'c3', 'c4']);
    expect(tela.noMapa()).toEqual(['c1', 'c2', 'c3', 'c4']);
    expect(tela.botao()).toContain('Ocultar 2 riscados');

    await tela.alternar();
    expect(tela.url()).toBe('/projetos/p1?corte=c1');
    expect(tela.linhas()).toEqual(['c1', 'c3']);
  });

  it('o link colado (ou a página recarregada) abre com eles à vista, e o voltar desfaz', async () => {
    const colado = await abrir(LIVE(), '/projetos/p1?riscados=visiveis');
    expect(colado.linhas()).toHaveLength(4);
    await limpar();

    const tela = await abrir(LIVE());
    await tela.alternar();
    await tela.ir(-1);
    expect(tela.linhas()).toEqual(['c1', 'c3']);
  });

  it('mostrar os riscados é escrita da tela: não vale como chegada nova para o foco da linha', async () => {
    const tela = await abrir(LIVE(), '/projetos/p1?corte=c2');
    await tela.alternar();
    expect(tela.roteador.state.location.state).toEqual({ escritaDaTela: true });
  });

  it('live sem riscado não ganha botão', async () => {
    const tela = await abrir([corte('c1', 1, 'proposto')]);
    expect(tela.botao()).toBe('');
  });

  it('um só: "1 riscado"', async () => {
    const tela = await abrir([corte('c1', 1, 'proposto'), corte('c2', 2, 'rejeitado')]);
    expect(tela.botao()).toContain('Mostrar 1 riscado<');
  });

  it('o rejeitado que consta no YouTube aparece: na tela ele é "No ar", não riscado', () => {
    const noAr = { status: { corte_id: 'x', youtube_url_publicado: 'https://youtu.be/x' }, corte: corte('x', 1, 'rejeitado') };
    expect(separarOsRiscados([noAr as never], false)).toEqual({ linhas: [noAr], riscados: 0 });
  });

  it('o resumo da live não soma os que não se veem (RN-05)', async () => {
    await abrir(LIVE());
    expect((h.chrome as Chrome).sub).toContain('2 cortes · 0 fire');
  });
});

describe('quando a lista fica sem linha por causa dos riscados', () => {
  it('todos riscados: diz isso, oferece mostrá-los e não oferece analisar a live', async () => {
    const tela = await abrir([corte('c1', 1, 'rejeitado'), corte('c2', 2, 'rejeitado')]);
    const html = renderToStaticMarkup(<ListaVazia {...tela.vazia()} />);
    expect(html).toContain('Todos os cortes desta live estão riscados');
    expect(html).toContain('Mostrar 2 riscados');
    expect(html).not.toContain('Analisar com a IA');
    const mapa = () => renderToStaticMarkup(<MapaDosCortes {...tela.props<Parameters<typeof MapaDosCortes>[0]>(MapaDosCortes)[0]} />);
    expect(mapa()).toContain('Só cortes riscados');
    expect(mapa()).not.toContain('Nenhum corte ainda');

    const vazio = ListaVazia(tela.vazia());
    expect(vazio.type).toBe(EstadoVazio);
    await tela.fazer(() => vazio.props.aoAgir!());
    expect(tela.linhas()).toEqual(['c1', 'c2']);
    expect(mapa()).toContain('2 cortes');
  });

  it('a busca só acha riscado: o botão conta os achados, não os da live toda', async () => {
    const tela = await abrir(LIVE());
    await tela.buscar('patrocinador');
    expect(tela.linhas()).toEqual([]);
    const html = renderToStaticMarkup(<ListaVazia {...tela.vazia()} />);
    expect(html).toContain('Nenhum corte com esse termo');
    expect(html).toContain('Mostrar 1 riscado<');
  });

  it('com o filtro "No ar" não há riscado a oferecer', async () => {
    const tela = await abrir(LIVE(), '/projetos/p1?filtro=no-ar');
    expect(tela.botao()).toBe('');
  });
});

describe('o que age na lista só alcança o que está à vista', () => {
  it('o riscado selecionado e depois ocultado sai da conta e do lote', async () => {
    const tela = await abrir(LIVE(), '/projetos/p1?riscados=visiveis');
    await tela.fazer(() => tela.linha('c1').onAlternarSelecao());
    await tela.fazer(() => tela.linha('c2').onAlternarSelecao());
    const lote = () => tela.props<{ total: number; aoAprovar: () => void }>(LoteDaSelecao)[0];
    expect(lote().total).toBe(2);

    await tela.alternar();
    expect(lote().total).toBe(1);
    await tela.fazer(() => lote().aoAprovar());
    expect(h.aprovar.mock.calls).toEqual([['c1']]);
  });

  it('▼ passa por cima do riscado oculto: um clique troca com a linha de baixo que se vê', async () => {
    const tela = await abrir(LIVE());
    expect([tela.linha('c1').podeSubir, tela.linha('c1').podeDescer]).toEqual([false, true]);
    expect([tela.linha('c3').podeSubir, tela.linha('c3').podeDescer]).toEqual([true, false]);
    tela.linha('c1').onMover(1);
    expect(h.reordenar).toHaveBeenLastCalledWith(['c2', 'c3', 'c1', 'c4']);
    tela.linha('c3').onMover(-1);
    expect(h.reordenar).toHaveBeenLastCalledWith(['c3', 'c1', 'c2', 'c4']);
  });

  it('com todos à vista a troca é a de sempre, com o vizinho; na ponta, nada', () => {
    const cortes = LIVE();
    const linhas = cortes.map((c) => ({ status: { corte_id: c.id } }));
    expect(moverEntreAsVisiveis(cortes, linhas, 'c1', 1)).toEqual(['c2', 'c1', 'c3', 'c4']);
    expect(moverEntreAsVisiveis(cortes, linhas, 'c4', 1)).toBeNull();
    expect(moverEntreAsVisiveis(cortes, linhas, 'nao-existe', 1)).toBeNull();
  });
});
