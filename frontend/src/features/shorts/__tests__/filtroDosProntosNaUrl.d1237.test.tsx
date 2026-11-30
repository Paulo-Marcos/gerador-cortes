import { afterEach, describe, expect, it, vi } from 'vitest';
import { abrirTela, elementos, textoDe } from '@/features/editor/__tests__/telaSemDom';

// D-1237 (DIRECAO §8.2) · Prontos para publicar: o chip mora em `?filtro=`. Recarregar, colar
// o link e o voltar do navegador caem no mesmo recorte.

const h = vi.hoisted(() => ({ prontos: [] as unknown[] }));

vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('@tanstack/react-query', async (original) => ({
  ...(await original<typeof import('@tanstack/react-query')>()),
  useQueryClient: () => ({ invalidateQueries: vi.fn() }),
}));
vi.mock('../useShortsProntos', async (original) => ({
  ...(await original<typeof import('../useShortsProntos')>()),
  useShortsProntos: () => ({ data: { shorts: h.prontos }, isLoading: false, isError: false, refetch: vi.fn() }),
}));
vi.mock('../useLotePublicacao', async (original) => ({
  ...(await original<typeof import('../useLotePublicacao')>()),
  useLoteAtual: () => ({ data: undefined }),
}));

const { default: ShortsProntosPage } = await import('../ShortsProntosPage');

const pronto = (id: string, tem_capa: boolean) => ({
  id,
  corte_id: 'c1',
  numero: 1,
  titulo: id,
  duracao_seg: 30,
  publicadas: [],
  pendentes: ['youtube'],
  post: { gerado: true, titulo: 'Post', hashtags: 1 },
  capa: { tem_capa, instante_seg: 0 },
});
h.prontos = [pronto('com-capa', true), pronto('sem-capa', false)];

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function abrir(entrada: string, antes: string[] = []) {
  const tela = await abrirTela(entrada, () => ShortsProntosPage(), { antes });
  limpar = tela.limpar;
  const chips = () => elementos(tela.arvore()).filter((e) => typeof e.props['aria-pressed'] === 'boolean');
  return {
    ...tela,
    ligados: () => chips().filter((c) => c.props['aria-pressed']).map((c) => textoDe(c).replace(/\s*\d+$/, '')),
    apertar: (rotulo: string) =>
      tela.fazer(() => (chips().find((c) => textoDe(c).startsWith(rotulo))!.props.onClick as () => void)()),
    cartoes: () =>
      elementos(tela.arvore())
        .map((e) => (e.props.pronto as { id: string } | undefined)?.id)
        .filter(Boolean),
  };
}

describe('D-1237 · o filtro de Prontos na URL', () => {
  it('sem parâmetro: "Todos" ligado e a lista inteira', async () => {
    const tela = await abrir('/prontos');
    expect(tela.ligados()).toEqual(['Todos']);
    expect(tela.cartoes()).toEqual(['com-capa', 'sem-capa']);
  });

  it('o link colado (ou a página recarregada) abre com o chip ligado e a lista recortada', async () => {
    const tela = await abrir('/prontos?filtro=sem_capa');
    expect(tela.ligados()).toEqual(['Sem capa']);
    expect(tela.cartoes()).toEqual(['sem-capa']);
  });

  it('filtro que não existe cai em "Todos"', async () => {
    const tela = await abrir('/prontos?filtro=inventado');
    expect(tela.ligados()).toEqual(['Todos']);
  });

  it('clicar num chip vai para a URL; "Todos" tira o parâmetro; o voltar desfaz um gesto por vez', async () => {
    const tela = await abrir('/prontos');
    await tela.apertar('Sem capa');
    expect(tela.url()).toBe('/prontos?filtro=sem_capa');
    expect(tela.cartoes()).toEqual(['sem-capa']);
    await tela.apertar('Todos');
    expect(tela.url()).toBe('/prontos');

    await tela.ir(-1);
    expect(tela.ligados()).toEqual(['Sem capa']);
    await tela.ir(-1);
    expect(tela.ligados()).toEqual(['Todos']);
  });
});
