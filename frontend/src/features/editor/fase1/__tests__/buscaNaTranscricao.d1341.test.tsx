import type { ReactElement, ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { abrirTela, elementos, textoDe, type Props } from '../../__tests__/telaSemDom';

// D-1341: a busca da transcrição filtra as linhas, e o destaque da que toca agora comparava
// o índice da lista INTEIRA com o da filtrada: acendia (e rolava até) outra fala, ou nenhuma.

vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<object>()),
  useCorte: () => ({ data: { projeto_id: 'p1' } }),
}));
vi.mock('@/features/diarizacao/useDiarizacao', async (original) => ({
  ...(await original<object>()),
  useFalantes: () => ({ data: { falantes: {} } }),
  useDiarizarCorte: () => ({ mutate: vi.fn(), isPending: false }),
}));

import { RightTabsPanel } from '../RightTabsPanel';

const LINHAS = [
  { start: 0, end: 5, texto: 'bom dia' },
  { start: 5, end: 10, texto: 'o imposto subiu' },
  { start: 10, end: 15, texto: 'vamos ao tema' },
  { start: 15, end: 20, texto: 'o imposto caiu' },
];

/** Abre o painel, vai à aba Transcrição e devolve a lista que ele monta. */
async function abrirTranscricao(currentTime: number) {
  const painel = await abrirTela('/', () =>
    RightTabsPanel({
      corteId: 'c1',
      desvios: [],
      selectedDesvioIdx: null,
      onSeek: vi.fn(),
      onGerarManual: vi.fn(),
      onGerarTrechosIA: vi.fn(),
      pendingTrechos: {},
      transcricao: LINHAS,
      currentTime,
      onAtualizarTranscricao: vi.fn(),
      transcricaoAtualizando: false,
    } as unknown as Parameters<typeof RightTabsPanel>[0]),
  );
  const aba = elementos(painel.arvore()).find((e) => e.props.label === 'Transcrição')!;
  await painel.fazer(aba.props.onClick as () => void);
  const lista = elementos(painel.arvore()).find((e) => 'linhas' in e.props)!;
  await painel.limpar();
  const Lista = lista.type as (props: Props) => ReactNode;
  return abrirTela('/', () => Lista(lista.props));
}

type Tela = Awaited<ReturnType<typeof abrirTranscricao>>;

const buscar = (tela: Tela, value: string) => {
  const campo = elementos(tela.arvore()).find((e) => e.props.name === 'busca')!;
  return tela.fazer(() => (campo.props.onChange as (e: unknown) => void)({ target: { value } }));
};

const falas = (tela: Tela): ReactElement<Props>[] =>
  elementos(tela.arvore()).filter((e) => e.type === 'button');
const acesas = (tela: Tela) =>
  falas(tela).filter((e) => String(e.props.className).includes('border-iris')).map(textoDe);

describe('busca na transcrição · o destaque segue a fala, não a posição (D-1341)', () => {
  it('sem busca, acende a fala que toca agora', async () => {
    const tela = await abrirTranscricao(16);
    expect(acesas(tela)).toEqual([expect.stringContaining('o imposto caiu')]);
    await tela.limpar();
  });

  it('com busca, a fala que toca continua acesa na posição nova', async () => {
    const tela = await abrirTranscricao(16);
    await buscar(tela, 'imposto');
    expect(falas(tela)).toHaveLength(2);
    expect(acesas(tela)).toEqual([expect.stringContaining('o imposto caiu')]);
    await tela.limpar();
  });

  it('com a fala atual fora do resultado, nenhuma outra acende no lugar dela', async () => {
    const tela = await abrirTranscricao(1);
    await buscar(tela, 'imposto');
    expect(falas(tela)).toHaveLength(2);
    expect(acesas(tela)).toEqual([]);
    await tela.limpar();
  });
});
