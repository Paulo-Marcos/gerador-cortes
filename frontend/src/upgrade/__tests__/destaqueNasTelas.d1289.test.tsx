// D-1289: a regra do destaque, conferida na tela montada. Os testes de regra dizem QUEM espera por
// você; estes dizem que a linha do corte, o cartão da live, a Biblioteca dentro da casca, o medidor, o
// mapa e as Novidades obedecem. As classes se comparam inteiras: `hover:text-aviso` não é `text-aviso`.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { botaoDeLuz } from '@/components/ui/button';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { MapaDaLive } from '@/components/ui/mapa-da-live';
import { MedidorDeEtapas } from '@/components/ui/medidor-de-etapas';
import { ToastProvider } from '@/components/ui/toaster';
import { criarRotuloDaAgulha } from '@/features/editor/fase1/agulhaDaOnda';
import NovidadesPage from '@/features/novidades/NovidadesPage';
import { CorteLinhaAp } from '@/features/projeto-detalhe/CorteLinhaAp';
import BibliotecaPage from '@/features/projetos/BibliotecaPage';
import { MolduraDeVideo } from '@/upgrade/MolduraDeVideo';
import { ProjetoCardAp } from '@/features/projetos/ProjetoCardAp';
import { corte, projeto } from '@/features/projetos/__tests__/fixtures/projetoDaSala';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { ProgressoRenderPanel } from '@/features/shorts/ProgressoRenderPanel';
import type { ProgressoRender } from '@/features/shorts/shortsApi';
import { novidadesKey } from '@/shared/chavesDeCache';
import type { Corte, Projeto, StatusExportCorte } from '@/types/models';
import { montarTira } from '../tiraDoCorte';
import type { Chrome } from '../UpgradeChrome';
import { UpgradeShell } from '../UpgradeShell';

// O efeito que publica o cabeçalho não roda no HTML estático: o gravador o entrega à casca.
const publicado = vi.hoisted(() => ({ chrome: {} as Chrome }));
vi.mock('@/upgrade/UpgradeChrome', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: Chrome) => void (publicado.chrome = chrome),
  useChrome: () => publicado.chrome,
}));

// As novidades da visita também nascem num efeito.
vi.mock('@/features/novidades/useNovidades', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/features/novidades/useNovidades')>();
  return { ...real, useNovidades: () => ({ ...real.useNovidades(), novasDaVisita: new Set(['a']) }) };
});

function desenhar(no: ReactNode, dados: [readonly unknown[], unknown][] = []) {
  const qc = new QueryClient();
  for (const [chave, valor] of dados) qc.setQueryData(chave, valor);
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={['/projetos']}>{no}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

/** As classes, inteiras, da etiqueta que casa com `marca`. */
function classes(html: string, marca: RegExp): string[] {
  const etiqueta = [...html.matchAll(/<[a-z][^>]*>/g)].map((m) => m[0]).find((e) => marca.test(e));
  if (!etiqueta) throw new Error(`nada casa com ${marca}`);
  return (/class="([^"]*)"/.exec(etiqueta)?.[1] ?? '').split(/\s+/);
}

// A chave da lista de lives (`useProjetos`).
const PROJETOS_KEY = ['projetos'];
const ACAO = /data-variant="link-de-acao"/;

describe('a ação de texto', () => {
  it('que espera vem na cor do destaque e já sublinhada; a comum, não', () => {
    const parada = classes(renderToStaticMarkup(<LinkDeAcao espera>Aprovar</LinkDeAcao>), ACAO);
    expect(parada).toEqual(expect.arrayContaining(['text-aviso', 'underline']));
    const comum = classes(renderToStaticMarkup(<LinkDeAcao>Editar</LinkDeAcao>), ACAO);
    expect(comum).not.toContain('text-aviso');
    expect(comum).not.toContain('underline');
  });
});

describe('a linha do corte', () => {
  const linha = (doCorte: Partial<Corte>, status: Partial<StatusExportCorte> = {}) =>
    desenhar(
      <CorteLinhaAp
        projetoId="p1"
        corte={corte({ is_fire: false, inicio_hms: '00:10:00', fim_hms: '00:20:00', ...doCorte })}
        status={{ ...statusExportPendente({ corte_id: 'c1', numero: 1, titulo: 'O erro do BC' }), ...status }}
        podeSubir
        podeDescer
        reordenando={false}
        onMover={vi.fn()}
        onEnviarYoutube={vi.fn()}
        onInformarUrl={vi.fn()}
        onLiberarPublicacao={vi.fn()}
        enviando={false}
        selecionado={false}
        onAlternarSelecao={vi.fn()}
      />,
    );

  it('acende no proposto e nas cenas por validar, que são decisão', () => {
    expect(classes(linha({ status: 'proposto' }), ACAO)).toContain('text-aviso');
    expect(classes(linha({ status: 'aprovado' }, { raw_pronto: true, cenas_geradas: true }), ACAO)).toContain('text-aviso');
  });

  it('fica neutra no aprovado que só precisa andar', () => {
    expect(classes(linha({ status: 'aprovado' }), ACAO)).not.toContain('text-aviso');
    expect(classes(linha({ status: 'aprovado' }, { raw_pronto: true }), ACAO)).not.toContain('text-aviso');
  });
});

describe('o medidor de etapas', () => {
  const atual = (status: Partial<StatusExportCorte>) =>
    classes(
      renderToStaticMarkup(
        <MedidorDeEtapas tira={montarTira({ ...statusExportPendente({ corte_id: 'c1', numero: 1, titulo: 'X' }), ...status })} />,
      ),
      /data-estado="agora"/,
    );

  it('a etapa atual diz de quem é a vez: sua, do app, ou só onde parou', () => {
    expect(atual({ raw_pronto: true, cenas_geradas: true })).toContain('bg-aviso');
    expect(atual({ raw_pronto: true, cenas_em_geracao: true })).toContain('bg-info');
    const parada = atual({});
    expect(parada).not.toContain('bg-aviso');
    expect(parada).not.toContain('bg-info');
    expect(parada).toContain('shadow-[inset_0_0_0_2px_var(--cc-fg)]');
  });
});

// Uma live por passo do caminho: [o que falta, os números dela, é decisão sua?]
const LIVES: [string, Partial<Projeto>, boolean][] = [
  ['rever os cortes', { total_cortes: 4 }, true],
  ['renderizar', { total_cortes: 4, total_aprovados: 2 }, false],
  ['escrever os metadados', { total_cortes: 4, total_aprovados: 2, total_video_pronto: 2 }, false],
  ['publicar', { total_cortes: 2, total_aprovados: 2, total_video_pronto: 2, total_com_meta: 2 }, true],
  ['nada, ainda baixando', { status: 'baixando' }, false],
  ['nada, baixando o vídeo de novo', { total_cortes: 1, total_aprovados: 1, total_publicados: 1, rebaixando_video: true }, false],
];

describe.each(LIVES)('a live em que falta %s', (_falta, numeros, decisao) => {
  it('o cartão acende a ação só se for decisão', () => {
    const acao = classes(desenhar(<ProjetoCardAp projeto={projeto(numeros)} />), ACAO);
    expect(acao.includes('text-aviso')).toBe(decisao);
  });

  it('a Biblioteca, dentro da casca, acende a frase da casa na mesma condição', () => {
    const dados: [readonly unknown[], unknown][] = [[PROJETOS_KEY, [projeto(numeros)]]];
    desenhar(<BibliotecaPage />, dados);
    const frase = publicado.chrome.sub as string;
    expect(frase).toBeTruthy();
    const html = desenhar(<UpgradeShell>tela</UpgradeShell>, dados);
    const doSub = html.slice(0, html.indexOf(`>${frase}`) + 1);
    expect(classes(doSub.slice(doSub.lastIndexOf('<')), /./).includes('text-aviso')).toBe(decisao);
  });
});

it('a fita da live convida quando há corte por aprovar ou tudo pronto para publicar', () => {
  const fita = (p: Partial<Projeto>) => /data-tom="(\w+)"/.exec(desenhar(<ProjetoCardAp projeto={projeto(p)} />))?.[1];
  expect([LIVES[0], LIVES[1], LIVES[3]].map(([, numeros]) => fita(numeros))).toEqual(['convite', 'neutro', 'convite']);
});

it('a live publicada em parte não diz que o app está em curso', () => {
  const html = desenhar(<ProjetoCardAp projeto={projeto({ total_cortes: 4, total_aprovados: 4, total_video_pronto: 4, total_com_meta: 4, total_publicados: 2 })} />);
  expect(html).toContain('data-tom="neutro"');
  expect(html).toContain('Publicar 2 cortes');
  expect(classes(html, ACAO)).toContain('text-aviso');
});

describe('o que é lugar, notícia ou falha não usa o destaque', () => {
  it('o corte aberto no mapa leva o contorno de foco', () => {
    const html = renderToStaticMarkup(
      <MapaDaLive duracaoSeg={3600} abertoId="a" cortes={[{ id: 'a', numero: 1, nome: 'A', inicioSeg: 0, fimSeg: 600, estado: 'aprovado' }]} />,
    );
    expect(classes(html, /data-corte="a"/)).toContain('aria-[current=true]:ring-foco');
    expect(html).not.toMatch(/feixe/);
  });

  it('a versão com novidades é notícia', () => {
    const novidade = { chave: 'a', categoria: 'added', titulo_original: 'X.', texto_original: 'X.', demandas: [], traducao: null, nova: true };
    const html = desenhar(<NovidadesPage />, [[novidadesKey, [{ versao: 'Unreleased', data: null, novidades: [novidade] }]]]);
    expect(html).toContain('1 nova');
    expect(html).not.toContain('data-tom="convite"');
  });

  it('no render do short, o passo em curso é azul e o que falhou é erro', () => {
    const progresso = {
      estagio: 'final', concluido: false, erro: null, fila: false, decorrido_seg: 3,
      passos: [{ id: 'a', label: 'Cortar', status: 'rodando' }, { id: 'b', label: 'Juntar', status: 'erro' }],
    } as unknown as ProgressoRender;
    const html = desenhar(<ProgressoRenderPanel progresso={progresso} shortId="s1" />);
    expect(html).toMatch(/animate-spin text-info/);
    expect(html).toMatch(/font-semibold text-erro">Juntar/);
    expect(html).not.toContain('text-aviso');
  });
});

describe('precisão antes de estilo', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('o rótulo da agulha do editor vai na tinta de foco', () => {
    const rotulo = { style: { cssText: '' }, setAttribute: () => undefined };
    vi.stubGlobal('document', { createElement: () => rotulo });
    criarRotuloDaAgulha();
    expect(rotulo.style.cssText).toContain('background:var(--cc-foco)');
    expect(rotulo.style.cssText).not.toContain('feixe');
  });

  it('a capa aparece como é: dentro da moldura só há a capa, e a moldura não tem sombra interna', () => {
    const html = renderToStaticMarkup(<MolduraDeVideo><img src="/c.jpg" alt="" /></MolduraDeVideo>);
    expect(html).toMatch(/<span[^>]*><img[^>]*\/><\/span><\/span>$/);
    expect(html).not.toMatch(/inset|gradient|before:|after:/);
  });

  it('o botão primário é cor cheia, sem brilho em volta', () => {
    const sombras = botaoDeLuz({ variante: 'primario' }).split(/\s+/).filter((c) => /^(hover:|active:)?shadow/.test(c));
    expect(sombras).toEqual(['shadow-feixe']);
  });
});
