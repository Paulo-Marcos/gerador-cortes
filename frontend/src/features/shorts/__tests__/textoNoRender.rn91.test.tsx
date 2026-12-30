import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { PostDoShortApi, ShortSugerido } from '../shortsApi';

// RN-91: o render escreve título e descrição no servidor. A tela acompanha, conta quando o
// texto faltou, e não deixa o nome provisório chegar à capa.

type Clicavel = { children?: ReactNode; disabled?: boolean; onClick?: (e: unknown) => void };
const h = vi.hoisted(() => ({ botoes: [] as unknown[] }));

vi.mock('@/components/ui/button', async (original) => {
  const { Button, ...resto } = await original<typeof import('@/components/ui/button')>();
  return {
    ...resto,
    Button: (props: Parameters<typeof Button>[0]) => {
      h.botoes.push(props);
      return <Button {...props} />;
    },
  };
});
vi.mock('@/components/ui/modal', () => ({
  Modal: ({ open, children }: { open: boolean; children: ReactNode }) => (open ? <div>{children}</div> : null),
}));

const { AcoesRapidasDoShort, GerarCapaComIA } = await import('../AcoesRapidasDoShort');
const { CapaModal } = await import('../CapaModal');
const { FaltaOTexto } = await import('../FaltaOTexto');
const { PainelPublicacao } = await import('../PainelPublicacao');
const { PostModal } = await import('../PostModal');
const { shortsApi } = await import('../shortsApi');
const { api } = await import('@/shared/api/client');
const { guardarPost, lerPost } = await import('../releituraDoPost');
const { camposDepoisDaLeitura } = await import('../useCamposDoPost');
const { postDoShortKey, promptDaCapaKey, useRenderizarShort } = await import('../useShortsDoCorte');

const IMPEDIMENTO = 'Este short ainda não tem título. Escreva o título ou o gancho dele antes.';
const VAZIO: PostDoShortApi = {
  titulo: '', descricao: '', hashtags: [], gerado: false, escrevendo: false, erro: '', sem_titulo: true,
};
const ESCRITO: PostDoShortApi = { ...VAZIO, titulo: 'O juro que ninguém vê', gerado: true, sem_titulo: false };
const SHORT = {
  id: 's1', corte_id: 'c1', titulo: 'Trecho manual #3', status: 'renderizado', gancho_tela: '', segmentos: [],
} as unknown as ShortSugerido;

function novoCache(post?: Partial<PostDoShortApi>, impedimento = '') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (post) qc.setQueryData(postDoShortKey('s1'), { ...VAZIO, ...post });
  qc.setQueryData(promptDaCapaKey('s1'), { prompt: '', impedimento });
  return qc;
}

function desenhar(tela: ReactNode, qc: QueryClient) {
  h.botoes.length = 0;
  return renderToStaticMarkup(<QueryClientProvider client={qc}>{tela}</QueryClientProvider>);
}

const botao = (texto: string) =>
  (h.botoes as Clicavel[]).find((b) => [b.children].flat().includes(texto));
const clicar = (texto: string) => botao(texto)!.onClick!({ stopPropagation: () => undefined });

beforeEach(() => vi.restoreAllMocks());

describe('RN-91 · o texto que o render escreve', () => {
  const aviso = (post: Partial<PostDoShortApi>, renderizado = true) =>
    desenhar(<FaltaOTexto shortId="s1" renderizado={renderizado} />, novoCache(post));

  it('enquanto a IA escreve, diz isso e não oferece outro disparo', () => {
    expect(aviso({ escrevendo: true })).toContain('A IA está escrevendo título e descrição');
    expect(botao('Tentar de novo')).toBeUndefined();
  });

  it('se a IA falhou, conta que o vídeo ficou sem texto e por quê', () => {
    const html = aviso({ erro: 'a IA não respondeu a tempo' });
    expect(html).toContain('Faltou o título e a descrição');
    expect(html).toContain('a IA não respondeu a tempo');
  });

  it('"Tentar de novo" pede o texto', async () => {
    const gerar = vi.spyOn(shortsApi, 'gerarPost').mockResolvedValue(ESCRITO);
    aviso({ erro: 'caiu' });
    clicar('Tentar de novo');
    await vi.waitFor(() => expect(gerar).toHaveBeenCalledOnce());
    expect(gerar.mock.calls[0]![0]).toBe('s1');
  });

  it('"Tentar de novo" não escolhe IA na requisição: quem decide é a etapa do canal (RN-89)', async () => {
    const post = vi.spyOn(api, 'POST').mockResolvedValue({ data: ESCRITO, response: new Response() } as never);
    aviso({ erro: 'caiu' });
    clicar('Tentar de novo');
    await vi.waitFor(() => expect(post).toHaveBeenCalledOnce());
    const [rota, opcoes] = post.mock.calls[0]! as unknown as [string, { params: { query: { provider?: string } } }];
    expect(rota).toBe('/api/shorts/{short_id}/post/gerar');
    expect(opcoes.params.query.provider).toBeUndefined();
  });

  it('short renderizado antes desta regra, sem post, também avisa', () => {
    expect(aviso({})).toContain('Faltou o título e a descrição');
  });

  it('com o texto escrito, ou antes do render, não diz nada', () => {
    expect(aviso(ESCRITO)).toBe('');
    expect(aviso({}, false)).toBe('');
  });

  it('as ações do trecho mostram o aviso', () => {
    const html = desenhar(
      <AcoesRapidasDoShort
        short={SHORT} corteId="c1" faltaCapa={false} onAbrirCapa={() => undefined} onEscreverTitulo={() => undefined}
      />,
      novoCache({ erro: 'caiu' }),
    );
    expect(html).toContain('Faltou o título e a descrição');
  });

  it('disparar o render relê o post, para acompanhar a escrita, e não o escreve pela tela', async () => {
    vi.spyOn(shortsApi, 'renderizar').mockResolvedValue({} as never);
    const gerar = vi.spyOn(shortsApi, 'gerarPost').mockResolvedValue(ESCRITO);
    const qc = novoCache({});
    let renderizar!: ReturnType<typeof useRenderizarShort>;
    const Tela = () => {
      renderizar = useRenderizarShort('c1');
      return null;
    };
    desenhar(<Tela />, qc);
    await renderizar.mutateAsync('s1');
    expect(qc.getQueryState(postDoShortKey('s1'))?.isInvalidated).toBe(true);
    expect(gerar).not.toHaveBeenCalled();
  });
});

describe('RN-91 · quando o texto chega', () => {
  const LISTA = ['shorts', 'corte', 'c1'];

  it('a escrita que acabou relê a lista (o short mudou de nome) e solta a capa', async () => {
    vi.spyOn(shortsApi, 'obterPost').mockResolvedValue(ESCRITO);
    const qc = novoCache({ escrevendo: true }, IMPEDIMENTO);
    qc.setQueryData(LISTA, { shorts: [SHORT] });
    await lerPost(qc, 's1');
    expect(qc.getQueryState(LISTA)?.isInvalidated).toBe(true);
    expect(qc.getQueryState(promptDaCapaKey('s1'))?.isInvalidated).toBe(true);
  });

  it('leitura comum do post não relê a lista', async () => {
    vi.spyOn(shortsApi, 'obterPost').mockResolvedValue(ESCRITO);
    const qc = novoCache({});
    qc.setQueryData(LISTA, { shorts: [SHORT] });
    await lerPost(qc, 's1');
    expect(qc.getQueryState(LISTA)?.isInvalidated).toBe(false);
  });

  it('gravar o post pela tela também troca o nome e solta a capa', () => {
    const qc = novoCache({}, IMPEDIMENTO);
    qc.setQueryData(LISTA, { shorts: [SHORT] });
    guardarPost(qc, 's1', ESCRITO);
    expect(qc.getQueryData(postDoShortKey('s1'))).toEqual(ESCRITO);
    expect(qc.getQueryState(LISTA)?.isInvalidated).toBe(true);
    expect(qc.getQueryState(promptDaCapaKey('s1'))?.isInvalidated).toBe(true);
  });

  it('apagar um campo também é tocar nele: a leitura seguinte não o traz de volta', () => {
    const antes = { titulo: 'velho', descricao: 'd0', tags: 't0' };
    const lidos = { titulo: 'novo', descricao: 'd1', tags: 't1' };
    expect(camposDepoisDaLeitura({ ...antes, descricao: '' }, antes, lidos)).toEqual({ ...lidos, descricao: '' });
  });

  it('entra nos campos que ninguém tocou, e nunca por cima do que se está digitando', () => {
    const vazio = { titulo: '', descricao: '', tags: '' };
    const daIa = { titulo: 'da IA', descricao: 'd', tags: 't' };
    const digitando = { ...vazio, titulo: 'o meu' };
    expect(camposDepoisDaLeitura(vazio, vazio, daIa)).toEqual(daIa);
    expect(camposDepoisDaLeitura(digitando, vazio, daIa)).toEqual({ ...daIa, titulo: 'o meu' });
    expect(camposDepoisDaLeitura(digitando, null, daIa)).toEqual(daIa);
  });
});

describe('RN-91 · a capa nunca sai escrita "Trecho manual"', () => {
  it('sem título nem gancho, o botão desliga, explica e oferece "Escrever título"', () => {
    const abrir = vi.fn();
    const html = desenhar(<GerarCapaComIA shortId="s1" onEscreverTitulo={abrir} />, novoCache({}, IMPEDIMENTO));
    expect(html).toContain(IMPEDIMENTO);
    expect(botao('Gerar capa com IA')?.disabled).toBe(true);
    clicar('Escrever título');
    expect(abrir).toHaveBeenCalledOnce();
  });

  it('com a IA já escrevendo o título, diz que a capa libera em seguida', () => {
    const html = desenhar(
      <GerarCapaComIA shortId="s1" onEscreverTitulo={() => undefined} />,
      novoCache({ escrevendo: true }, IMPEDIMENTO),
    );
    expect(html).toContain('A capa libera assim que ele chegar');
    expect(botao('Escrever título')).toBeUndefined();
  });

  it('com título ou gancho de verdade, segue como sempre', () => {
    const html = desenhar(<GerarCapaComIA shortId="s1" />, novoCache(ESCRITO));
    expect(botao('Gerar capa com IA')?.disabled).toBe(false);
    expect(html).not.toContain('Escrever título');
  });

  it('no modal da capa, o prompt desliga e subir a arte pronta continua livre', () => {
    const html = desenhar(
      <CapaModal open onClose={() => undefined} short={SHORT} onEscreverTitulo={() => undefined} />,
      novoCache({}, IMPEDIMENTO),
    );
    expect(html).toContain(IMPEDIMENTO);
    expect(botao('Escrever título')).toBeDefined();
    expect(botao('Escolher a imagem')?.disabled).toBe(false);
  });
});

describe('RN-91 · a tela não promete publicar como "Trecho manual"', () => {
  it('no modal do post', () => {
    const html = desenhar(<PostModal open onClose={() => undefined} short={SHORT} />, novoCache({}));
    expect(html).toContain('sem ele, não dá para publicar nem gerar a capa');
    expect(html).not.toContain('a publicação usa');
  });

  it('no painel de publicação', () => {
    const html = desenhar(
      <PainelPublicacao short={SHORT} corteId="c1" onEscreverPost={() => undefined} onEscolherCapa={() => undefined} />,
      novoCache({}),
    );
    expect(html).toContain('falta o título: escreva para poder publicar');
    expect(html).not.toContain('vai publicar como');
  });
});
