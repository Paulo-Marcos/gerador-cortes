// RN-70: a curva de retenção em palavras e em coordenadas. O normal e as marcas vêm do
// backend; aqui só se escolhe a frase, que descreve e não explica o porquê.
import { formatarSeg } from './analisesFormat';
import type { AberturaDoVideo, CurvaDeRetencao, CurvaNormalDoCanal, MarcaDaCurva } from './api';
import { diaMesAno } from './frenteAoCanal';

export const PLANO = { largura: 800, altura: 260 };

/** 0,684 vira "68%": a curva é medida em passos de 1% do vídeo, e a casa decimal sobra. */
export const emPorcento = (fracao: number) => `${Math.round(fracao * 100)}%`;

const emPontos = (fracao: number) => {
  const n = Math.round(Math.abs(fracao) * 100);
  return `${n} ${n === 1 ? 'ponto' : 'pontos'}`;
};

/** O alto do gráfico: 100%, ou o múltiplo de 20% que couber quem voltou para rever. */
export const topoDoGrafico = (...curvas: (readonly number[])[]) =>
  Math.max(1, Math.ceil(Math.max(...curvas.flat()) * 5 - 1e-9) / 5);

/** Cada valor vale por 1% do vídeo: o ponto fica no meio do trecho dele. */
export const xDoPonto = (i: number, pontos: number) => ((i + 0.5) / pontos) * PLANO.largura;
export const yDoValor = (valor: number, topo: number) => PLANO.altura * (1 - valor / topo);

export const tracar = (pontos: readonly number[], topo: number) =>
  pontos
    .map((v, i) => `${i ? 'L' : 'M'}${xDoPonto(i, pontos.length).toFixed(1)} ${yDoValor(v, topo).toFixed(1)}`)
    .join('');

/** O ponto da curva sob uma posição de 0 a 1 na largura do gráfico. */
export const pontoSob = (posicao: number, pontos: number) =>
  Math.min(pontos - 1, Math.max(0, Math.floor(posicao * pontos)));

/** O trecho do vídeo que o ponto cobre: "4:00 a 4:06". */
export const trechoDoPonto = (i: number, pontos: number, duracaoSeg: number) =>
  falarDoTrecho({ inicio_seg: (i / pontos) * duracaoSeg, fim_seg: ((i + 1) / pontos) * duracaoSeg });

export function falarDoTrecho({ inicio_seg, fim_seg }: Pick<MarcaDaCurva, 'inicio_seg' | 'fim_seg'>): string {
  const [de, ate] = [formatarSeg(inicio_seg), formatarSeg(fim_seg)];
  return de === ate ? `em ${de}` : `${de} a ${ate}`;
}

export function falarDaAbertura({ segundo, ficaram, normal }: AberturaDoVideo): string {
  const quanto = `Aos ${segundo} segundos, ${emPorcento(ficaram)} do público seguia assistindo`;
  return normal === null ? `${quanto}.` : `${quanto}; o normal do canal é ${emPorcento(normal)}.`;
}

export function falarDoNormal({ base, base_desde, faltam }: CurvaNormalDoCanal, tipo: CurvaDeRetencao['tipo']): string {
  const quais = tipo === 'corte' ? 'cortes de duração parecida' : 'shorts';
  if (faltam > 0) {
    const curvas = faltam === 1 ? 'falta 1 curva' : `faltam ${faltam} curvas`;
    return `Ainda sem o normal do canal: ${curvas} de ${quais} publicados antes deste.`;
  }
  const desde = base_desde ? ` desde ${diaMesAno(base_desde)},` : '';
  return `O normal é o meio de ${base} ${quais} publicados${desde} antes deste.`;
}

export const falarDaQueda = (queda: MarcaDaCurva) => `${emPontos(queda.variacao)} a menos`;

export function falarDeQuemSegura({ variacao }: MarcaDaCurva): string {
  if (variacao >= 0.01) return `${emPontos(variacao)} a mais`;
  // O trecho longo pode somar mais que isso, ainda que devagar.
  return variacao < -0.01 ? `só ${emPontos(variacao)} a menos` : 'quase ninguém saiu';
}

/** Por que não há curva para mostrar; `null` quando há. */
export function falarDaFalta(curva: CurvaDeRetencao): string | null {
  switch (curva.estado) {
    case 'pronta':
      return null;
    case 'pouco_publico':
      return `Este vídeo teve menos de ${curva.minimo_de_views} views engajadas em 28 dias. Com tão pouca gente, cada pessoa que sai mexe a curva, e ela não diz nada sobre o vídeo.`;
    case 'na_fila':
      return 'A curva deste vídeo ainda não foi buscada. O app busca um grupo por dia, dos mais novos aos mais antigos.';
    case 'falhou':
      return curva.tenta_de_novo_em
        ? `O YouTube não devolveu a curva. Nova tentativa a partir de ${diaMesAno(curva.tenta_de_novo_em)}.`
        : 'O YouTube não devolveu a curva, e o app parou de tentar.';
  }
}
