// RN-88: o que a sincronia do short diz ao operador, e a imagem que a prévia mostra.
//
// Positivo é a boca aparecer DEPOIS da voz; corrigir é adiantar a imagem.
import type { Schema } from '@/shared/api';
import type { PedacoDaPrevia } from '@/features/editor/fase1/regrasDaParte';
import { efetivos } from './segmentosDoShort';

export type SincroniaDoShort = Schema<'SincroniaDoShortResponse'>;
export type AlvoDaSincronia = SincroniaDoShort['alvo'];
type Situacao = SincroniaDoShort['automatico']['situacao'];

const lado = (ms: number) => `${ms > 0 ? 'depois' : 'antes'} da voz`;
/** O medido leva até uns 130 ms de erro: dizer os milissegundos prometeria demais. */
const cercaDe = (ms: number) => `cerca de ${(Math.abs(ms) / 1000).toFixed(1).replace('.', ',')} s`;

const O_QUE_O_AUTOMATICO_FEZ: Record<Situacao, (ms: number) => string> = {
  corrige: (ms) => `Automático: a boca aparece ${cercaDe(ms)} ${lado(ms)}. O short corrige.`,
  no_tempo: () => 'Automático: a live está no tempo neste trecho.',
  ja_no_bruto: () => 'Não mexi, porque o bruto já sai corrigido aqui.',
  pouco: (ms) =>
    `Não mexi, porque a live parece só ${cercaDe(ms)} fora, e parte disso pode ser erro da medida. Se notar atraso, acerte à mão.`,
  ajustado_no_corte: () => 'Não mexi, porque você já acertou a sincronia no corte.',
  bruto_sem_registro: () =>
    'Não mexi, porque este bruto é antigo e não diz o que já foi corrigido. Refaça o bruto ou acerte à mão.',
  sem_bruto: () => 'O bruto deste corte não está mais no disco. Refaça o bruto para corrigir e renderizar.',
  sem_medida: () => 'A live ainda não foi medida. Meço ao renderizar (minutos, uma vez) e corrijo se precisar.',
  sem_live: () => 'Não mexi, porque a live não foi medida e o vídeo dela não está mais no disco.',
  sem_sinal: () => 'Não mexi, porque não deu para medir a boca nesta live.',
};

export function dizerSincronia(s: SincroniaDoShort): string {
  if (s.modo === 'automatico') return O_QUE_O_AUTOMATICO_FEZ[s.automatico.situacao](s.automatico.atraso_ms);
  if (s.modo === 'como_esta') return 'Por escolha sua, o short sai como o bruto.';
  return `À mão: corrige a boca que aparece ${Math.abs(s.atraso_ms ?? 0)} ms ${lado(s.atraso_ms ?? 0)} (soma ao que o bruto já fez).`;
}

export interface AvisoDaSincronia {
  tom: 'aviso' | 'inerte';
  texto: string;
  /** O aviso que se responde dizendo "conferi". */
  confere?: boolean;
}

/** O que pede atenção: primeiro o que o operador precisa conferir, depois o vídeo pronto. */
export function avisosDaSincronia(s: SincroniaDoShort): AvisoDaSincronia[] {
  const avisos: AvisoDaSincronia[] = [];
  if (s.bruto_mudou) {
    avisos.push({
      tom: 'aviso',
      texto: 'O bruto foi refeito depois do seu ajuste. Toque um trecho com fala e confira.',
      confere: true,
    });
  }
  if (s.video_desatualizado) {
    avisos.push({ tom: 'aviso', texto: 'O vídeo pronto saiu com outra sincronia. Renderize de novo para valer.' });
  } else if (s.video?.situacao === 'falhou') {
    avisos.push({ tom: 'aviso', texto: 'A medição da live falhou neste render, e o vídeo pronto saiu como o bruto.' });
  } else if (s.video?.conferencia) {
    avisos.push(dizerConferencia(s.video.conferencia));
  }
  return avisos;
}

function dizerConferencia({ situacao, sobra_ms }: Schema<'ConferenciaDaSincronia'>): AvisoDaSincronia {
  if (situacao === 'aplicado') {
    return {
      tom: 'inerte',
      texto: 'No vídeo pronto, a imagem andou o que foi pedido. Se a boca ficou certa, só assistindo.',
    };
  }
  if (situacao === 'fora') {
    return {
      tom: 'aviso',
      texto: `No vídeo pronto, a imagem ficou ${Math.abs(sobra_ms)} ms fora do pedido. Renderize de novo.`,
    };
  }
  return { tom: 'inerte', texto: 'Não deu para conferir o vídeo pronto.' };
}

/** O ajuste depois de um toque. Do automático, parte do que ele já corrige. */
export function somarPasso(s: SincroniaDoShort, passo: number): number {
  const deOnde = s.atraso_ms ?? (s.automatico.situacao === 'corrige' ? s.automatico.atraso_ms : 0);
  return Math.max(-s.maximo_ms, Math.min(s.maximo_ms, deOnde + passo));
}

/** Que imagem a prévia mostra em cada pedaço, igual ao que o render recorta. */
export function pedacosDoShort(
  s: SincroniaDoShort | undefined,
  short: Parameters<typeof efetivos>[0] | undefined,
): PedacoDaPrevia[] {
  if (!s || !short) return [];
  const pedacos: PedacoDaPrevia[] =
    s.atraso_ms === null
      ? s.automatico.pedacos.map(({ atraso_ms, ...onde }) => ({ ...onde, atrasoMs: atraso_ms, alvo: 'webcam' }))
      : efetivos(short).map(({ inicio_seg, fim_seg }) => ({
          inicio_seg,
          fim_seg,
          atrasoMs: s.atraso_ms ?? 0,
          alvo: s.alvo,
        }));
  // A prévia procura o primeiro pedaço à frente do cursor: a colagem pode vir fora de ordem.
  return pedacos.filter((p) => p.atrasoMs !== 0).sort((a, b) => a.inicio_seg - b.inicio_seg);
}

/** O que levar o ajuste aos outros shorts vai fazer, dito antes do clique. */
export function dizerAntesDeLevar({ mudam, renderizados }: SincroniaDoShort['outros']): string {
  const frase = `${mudam === 1 ? 'Muda 1 short' : `Muda ${mudam} shorts`} deste corte.`;
  if (renderizados === 0) return frase;
  return `${frase} ${renderizados === 1 ? '1 já renderizado vai pedir' : `${renderizados} já renderizados vão pedir`} novo render.`;
}

/** O que o operador lê depois de levar o ajuste aos outros shorts. */
export function dizerLevados({ mudados, mantidos }: Schema<'OutrosShorts'>): string {
  const mudou = mudados === 0 ? 'Nenhum outro short mudou.' : `${mudados === 1 ? '1 short mudou' : `${mudados} shorts mudaram`}.`;
  if (mantidos === 0) return mudou;
  return `${mudou} ${mantidos === 1 ? '1 já tinha ajuste seu e ficou' : `${mantidos} já tinham ajuste seu e ficaram`} como estava${mantidos === 1 ? '' : 'm'}.`;
}
