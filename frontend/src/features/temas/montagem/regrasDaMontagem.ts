import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { duracaoAVista } from '../regrasDaPagina';
import type { EscolhaDaMontagem, ItemDaMontagem, PapelDaPassagem } from './montagensApi';

// RN-66: o que se faz com a lista do vídeo. A ordem é a própria lista.

/** O limite é do backend (`TAMANHO_DA_PERGUNTA`); o campo só impede de passar dele. */
export const TAMANHO_DA_PERGUNTA = 300;

export const PAPEIS: { valor: PapelDaPassagem | 'nenhum'; rotulo: string }[] = [
  { valor: 'nenhum', rotulo: 'Sem papel definido' },
  { valor: 'abertura', rotulo: 'Abertura' },
  { valor: 'contexto', rotulo: 'Contexto' },
  { valor: 'desenvolvimento', rotulo: 'Desenvolvimento' },
  { valor: 'contraponto', rotulo: 'Contraponto' },
  { valor: 'conclusao', rotulo: 'Conclusão' },
];

type Pedaco = Pick<ItemDaMontagem, 'url_da_live' | 'inicio_seg' | 'fim_seg'>;
export const mesmoPedaco = (a: Pedaco, b: Pedaco) =>
  a.url_da_live === b.url_da_live && a.inicio_seg === b.inicio_seg && a.fim_seg === b.fim_seg;

/** Pelo pedaço, e não pelo id: guardada de novo, a mesma passagem volta com outro. */
export function passagensParaEscolher(
  passagens: readonly PassagemComOrigem[],
  temaId: string,
  itens: readonly ItemDaMontagem[],
): PassagemComOrigem[] {
  return passagens.filter((p) => p.tema_id === temaId && !itens.some((item) => mesmoPedaco(item, p)));
}

export function itemDaPassagem(p: PassagemComOrigem): ItemDaMontagem {
  return {
    passagem_id: p.id,
    url_da_live: p.url_da_live,
    titulo_da_live: p.titulo_da_live ?? '',
    data_da_live: p.data_da_live,
    inicio_seg: p.inicio_seg,
    fim_seg: p.fim_seg,
    fala: p.fala,
    pergunta: '',
    papel: null,
  };
}

export function moverItem<T>(lista: readonly T[], de: number, para: number): T[] {
  const nova = [...lista];
  const [item] = nova.splice(de, 1);
  nova.splice(para, 0, item);
  return nova;
}

/** A soma do que cada cartão mostra, para a conta fechar com o que se vê. */
export const duracaoTotal = (itens: readonly Pedaco[]) =>
  itens.reduce((soma, item) => soma + duracaoAVista(item), 0);

export const escolhasDosItens = (itens: readonly ItemDaMontagem[]): EscolhaDaMontagem[] =>
  itens.map(({ passagem_id, pergunta, papel }) => ({ passagem_id, pergunta, papel }));
