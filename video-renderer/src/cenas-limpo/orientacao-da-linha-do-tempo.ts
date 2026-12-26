import { COLUNA } from "./Bloco";
import { MARGEM_NA_ZONA } from "./Enquadramento";

/**
 * D-1345: a linha do tempo olha o formato do espaço antes de se desenhar. Ela
 * só ficava em pé na coluna da compartilhada; na caixa do vídeo cheio saía
 * sempre deitada, com 1100 px, e a caixa estreita a encolhia até a letra sumir.
 */
type Espaco = { w: number; h: number };

/** O vão entre os marcos, nas duas orientações. */
export const VAO_ENTRE_MARCOS = 24;
/** Deitada sem caixa: a largura do catálogo. */
const LARGURA_DEITADA = 1100;
/** O menor marco legível ao lado de outro: cerca de 18 letras do título por linha. */
const LARGURA_MINIMA_DO_MARCO = 200;
/** Abaixo disto o texto quebraria a cada palavra; aí é melhor o card encolher. */
const LARGURA_MINIMA_EM_PE = 240;
/** Estimativa da altura de um marco em pé (data, título, detalhe e vão) e do kicker. */
const ALTURA_DO_MARCO = 120;
const ALTURA_DO_KICKER = 48;

const larguraNecessaria = (marcos: number): number =>
  marcos * LARGURA_MINIMA_DO_MARCO + (marcos - 1) * VAO_ENTRE_MARCOS;

export interface DesenhoDaLinhaDoTempo {
  emPe: boolean;
  largura: number;
}

/**
 * Em pé quando o espaço é em pé. No espaço deitado, lado a lado se os marcos
 * cabem; apertados, vale a orientação que encolhe menos a letra. Sem espaço
 * definido (a tela inteira) é deitada, como no catálogo.
 *
 * `larguraPedida` é a do canal ou da caixa (`LarguraNaCaixaContext`). Ela nunca
 * passa do que o espaço comporta: o excesso voltaria a encolher a letra.
 */
export function desenhoDaLinhaDoTempo(
  marcos: number,
  espaco: Espaco | null,
  escala: number,
  larguraPedida: number | null,
): DesenhoDaLinhaDoTempo {
  if (!espaco) return { emPe: false, largura: larguraPedida ?? LARGURA_DEITADA };
  const w = Math.round((espaco.w * MARGEM_NA_ZONA) / escala);
  const h = (espaco.h * MARGEM_NA_ZONA) / escala;
  const necessaria = larguraNecessaria(marcos);
  const letraDeitada = Math.min(1, w / necessaria);
  const letraEmPe = Math.min(1, h / (marcos * ALTURA_DO_MARCO + ALTURA_DO_KICKER));
  const emPe = espaco.h > espaco.w || letraDeitada < letraEmPe;
  return emPe
    ? { emPe, largura: Math.max(LARGURA_MINIMA_EM_PE, Math.min(larguraPedida ?? COLUNA, w)) }
    : { emPe, largura: Math.max(necessaria, Math.min(larguraPedida ?? LARGURA_DEITADA, w)) };
}
