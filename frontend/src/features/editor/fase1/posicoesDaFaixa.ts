import type { Desvio } from '@/types/models';
import type { Schema } from '@/shared/api';
import { janelaDo } from './legendaDoTrecho';
import { classificarTrechos, type ClasseDoTrecho } from './origemDaBorda';
import { corDoSegmento } from './trechoBadge';

// D-1159 (DIRECAO §7.3): a filmstrip mora no MESMO eixo da onda. Quem rola e dá zoom é
// o wavesurfer; a faixa só lê a vista dele e põe cada quadro e cada véu no pixel em que
// o tempo dele cai na onda. Funções puras: a vista entra, posições saem.
//
// Os quadros têm largura fixa e ficam lado a lado, ancorados na onda (o quadro k começa
// no pixel k × largura dela): rolar desliza a faixa inteira, e o zoom muda o instante
// que cada quadro mostra, não o tamanho dele. É como a filmstrip de um editor de vídeo.

/** O que a faixa precisa saber da onda: rolagem e larguras em px, duração em segundos. */
export interface VistaDaOnda {
  rolagem: number;
  larguraVisivel: number;
  larguraTotal: number;
  duracao: number;
}

/** O quadro `i` do sprite mostra o instante `offset_sec + i * passo_seg` da live. */
export type PlanoDaFaixa = Pick<Schema<'FaixaDeQuadrosResponse'>, 'offset_sec' | 'passo_seg' | 'quantidade'>;

export interface QuadroNaTela {
  /** O lugar do quadro na onda: estável ao rolar, o React não remonta o elemento. */
  chave: number;
  esquerda: number;
  indice: number;
}

export interface VeuNaTela {
  indice: number;
  esquerda: number;
  largura: number;
  classe: ClasseDoTrecho;
  cor: string;
}

const pxPorSegundo = (vista: VistaDaOnda) => vista.larguraTotal / vista.duracao;
const ondaMedida = (vista: VistaDaOnda) => vista.duracao > 0 && vista.larguraTotal > 0;

/** Os quadros que aparecem na parte visível da onda, e qual quadro do sprite cada um mostra. */
export function quadrosVisiveis(
  vista: VistaDaOnda,
  plano: PlanoDaFaixa,
  audioOffsetSec: number,
  larguraDoQuadro: number,
): QuadroNaTela[] {
  if (!ondaMedida(vista) || plano.quantidade < 1 || larguraDoQuadro <= 0) return [];
  const primeiro = Math.floor(vista.rolagem / larguraDoQuadro);
  const fimVisivel = Math.min(vista.rolagem + vista.larguraVisivel, vista.larguraTotal);
  const quadros: QuadroNaTela[] = [];
  for (let k = primeiro; k * larguraDoQuadro < fimVisivel; k++) {
    const meio = (k + 0.5) * larguraDoQuadro / pxPorSegundo(vista) + audioOffsetSec;
    const indice = Math.round((meio - plano.offset_sec) / plano.passo_seg);
    quadros.push({
      chave: k,
      esquerda: k * larguraDoQuadro - vista.rolagem,
      indice: Math.max(0, Math.min(plano.quantidade - 1, indice)),
    });
  }
  return quadros;
}

/**
 * O véu de cada trecho que sai, na mesma conta da onda (`drawRegions`): o tempo da live
 * menos o offset do áudio, aparado no começo; fim antes do início fica fora.
 */
export function veusVisiveis(vista: VistaDaOnda, desvios: Desvio[], audioOffsetSec: number): VeuNaTela[] {
  if (!ondaMedida(vista)) return [];
  const classes = classificarTrechos(desvios);
  const veus: VeuNaTela[] = [];
  desvios.forEach((desvio, indice) => {
    const { inicio, fim } = janelaDo(desvio);
    const comeco = Math.max(0, inicio - audioOffsetSec);
    const final = fim - audioOffsetSec;
    if (!(final > comeco)) return;
    const esquerda = comeco * pxPorSegundo(vista) - vista.rolagem;
    const largura = (final - comeco) * pxPorSegundo(vista);
    if (esquerda + largura <= 0 || esquerda >= vista.larguraVisivel) return;
    veus.push({ indice, esquerda, largura, classe: classes[indice], cor: corDoSegmento(desvio) });
  });
  return veus;
}

/** O instante da live sob o pixel `x` da faixa: o mesmo da onda logo abaixo. */
export function tempoNaFaixa(vista: VistaDaOnda, x: number, audioOffsetSec: number): number {
  return (vista.rolagem + x) / pxPorSegundo(vista) + audioOffsetSec;
}
