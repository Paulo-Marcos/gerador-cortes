import type { PedacoDaPrevia, SincroniaMedida } from './regrasDaParte';

// A conta da prévia de uma parte, sem DOM: que imagem mostrar e como o segundo vídeo
// alcança o primeiro. O segundo vídeo é a MESMA fonte, tocando em t + atraso.

/** Quanto antes da parte o segundo vídeo já se posiciona, para a borda não piscar. */
const ANTECEDENCIA_SEG = 4;
/** Acima disto o segundo vídeo pula; abaixo, acerta o passo sem engasgar. */
const PULO_SEG = 0.5;
/** Fora disto a imagem do segundo vídeo seria de outro instante: não se mostra. */
const TOLERANCIA_SEG = 0.12;
/** Menos de meio quadro a 60 fps: já é o quadro certo. */
const PARADO_SEG = 0.008;

export interface MomentoDaParte {
  pedaco: PedacoDaPrevia;
  dentro: boolean;
}

/** O pedaço em que o vídeo está, ou o próximo que chega logo. */
export function momentoDaParte(pedacos: PedacoDaPrevia[], t: number): MomentoDaParte | null {
  const pedaco = pedacos.find((p) => t < p.fim_seg);
  if (!pedaco || pedaco.inicio_seg - t > ANTECEDENCIA_SEG) return null;
  return { pedaco, dentro: t >= pedaco.inicio_seg };
}

export interface PassoDoSegundoVideo {
  mostrar: boolean;
  tocar: boolean;
  irPara?: number;
  velocidade?: number;
}

/** O que fazer com o segundo vídeo neste instante. */
export function passoDoSegundoVideo(
  momento: MomentoDaParte,
  principal: { t: number; parado: boolean; velocidade: number },
  segundo: { t: number; buscando: boolean; duracao: number; demoraDoPulo: number },
): PassoDoSegundoVideo {
  const { pedaco, dentro } = momento;
  const alvo = (dentro ? principal.t : pedaco.inicio_seg) + pedaco.atrasoMs / 1000;
  // Sem fonte (antes do zero ou depois do fim da live) vale a imagem original, como no bruto.
  if (alvo < 0 || alvo >= segundo.duracao) return { mostrar: false, tocar: false };
  const tocar = dentro && !principal.parado;
  if (segundo.buscando) return { mostrar: false, tocar };
  const erro = segundo.t - alvo;
  if (!tocar) return Math.abs(erro) > PARADO_SEG ? { mostrar: false, tocar, irPara: alvo } : { mostrar: dentro, tocar };
  // Pular leva tempo, e o principal segue tocando: mira onde ele vai estar.
  if (Math.abs(erro) > PULO_SEG) {
    return { mostrar: false, tocar, irPara: alvo + segundo.demoraDoPulo * principal.velocidade };
  }
  return {
    mostrar: Math.abs(erro) <= TOLERANCIA_SEG,
    tocar,
    velocidade: principal.velocidade * (1 - Math.max(-0.5, Math.min(0.5, erro * 3))),
  };
}

/**
 * O recorte do segundo vídeo no alvo da parte. Embaixo, `--controles` abre lugar para a
 * barra do player quando ela aparece: por cima dela, a imagem esconderia o tempo.
 */
export function recorteDoAlvo(alvo: PedacoDaPrevia['alvo'], caixas?: SincroniaMedida['caixas']): string {
  const caixa = alvo === 'imagem' ? { x: 0, y: 0, w: 1, h: 1 } : caixas?.[alvo];
  if (!caixa) return 'inset(100%)';
  const pct = (fracao: number) => `${Math.round(fracao * 100_000) / 1000}%`;
  const embaixo = pct(1 - caixa.y - caixa.h);
  return `inset(${pct(caixa.y)} ${pct(1 - caixa.x - caixa.w)} max(${embaixo}, var(--controles, 0px)) ${pct(caixa.x)})`;
}
