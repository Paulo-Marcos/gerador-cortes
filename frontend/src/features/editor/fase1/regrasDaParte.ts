import type { Schema } from '@/shared/api';
import { hmsParaSeg, segParaHms, validarHms } from '../timeUtils';

// RN-64: a sincronia de uma PARTE do corte. O que anda é a imagem; a voz fica. A regra
// é a de `backend/app/domain/corte/sincronia_por_parte.py`, e a conta da prévia tem de
// ser a mesma de lá: a prévia que diverge do bruto ensina o ajuste errado.

export type ParteDaSincronia = Schema<'ParteDaSincroniaSchema'>;
export type AlvoDaParte = ParteDaSincronia['alvo'];
export type SincroniaMedida = Schema<'SincroniaDoCorteResponse'>;
export type ParteAutomatica = Schema<'ParteAutomatica'>;
type AutomaticaDaPrevia = Pick<ParteAutomatica, 'camada' | 'atraso_ms' | 'trechos'>;
type Intervalo = Pick<ParteDaSincronia, 'inicio_seg' | 'fim_seg'>;

export const ATRASO_MAXIMO_MS = 10_000;
export const DURACAO_MINIMA_SEG = 0.5;
export const PARTES_MAXIMAS = 20;
/** O tamanho com que a parte nasce, até o operador marcar o fim. */
const DURACAO_INICIAL_SEG = 5;

export const NOME_DO_ALVO: Record<AlvoDaParte, string> = {
  webcam: 'webcam',
  tela: 'tela',
  imagem: 'imagem toda',
};

const cruzam = (a: Intervalo, b: Intervalo) => a.inicio_seg < b.fim_seg && a.fim_seg > b.inicio_seg;
export const emOrdem = <T extends Intervalo>(partes: T[]) => [...partes].sort((a, b) => a.inicio_seg - b.inicio_seg);

/** O que impede de guardar a parte, na língua do operador; `null` quando ela cabe. */
export function problemaDaParte(parte: ParteDaSincronia, outras: ParteDaSincronia[]): string | null {
  if (parte.fim_seg - parte.inicio_seg < DURACAO_MINIMA_SEG) {
    return 'O fim precisa ficar pelo menos meio segundo depois do início.';
  }
  if (Math.abs(parte.atraso_ms) > ATRASO_MAXIMO_MS) return 'O ajuste de uma parte vai até 10 segundos.';
  const vizinha = outras.find((o) => cruzam(o, parte));
  return vizinha ? `Cruza com a parte que começa em ${segParaHms(vizinha.inicio_seg)}.` : null;
}

/** Troca a parte `indice` (ou acrescenta, sem índice) e diz onde ela ficou na ordem. */
export function guardarParte(partes: ParteDaSincronia[], parte: ParteDaSincronia, indice?: number) {
  const lista = emOrdem([...partes.filter((_, i) => i !== indice), parte]);
  return { partes: lista, indice: lista.indexOf(parte) };
}

/**
 * A parte que nasce no cursor, com o valor que já vale ali, para nada mudar até o
 * operador mexer. `null` quando não cabe meio segundo antes da próxima parte ou do fim.
 */
export function criarParteNoCursor(
  corte: Intervalo,
  partes: ParteDaSincronia[],
  cursorSeg: number,
  ajusteInteiroMs: number,
): ParteDaSincronia | null {
  const inicio = cursorSeg >= corte.inicio_seg && cursorSeg < corte.fim_seg ? cursorSeg : corte.inicio_seg;
  const proxima = emOrdem(partes).find((p) => p.fim_seg > inicio);
  const limite = Math.min(corte.fim_seg, proxima?.inicio_seg ?? Infinity);
  const parte: ParteDaSincronia = {
    inicio_seg: arredondar(inicio),
    fim_seg: arredondar(Math.min(limite, inicio + DURACAO_INICIAL_SEG)),
    atraso_ms: ajusteInteiroMs,
    alvo: 'webcam',
  };
  return problemaDaParte(parte, partes) ? null : parte;
}

const arredondar = (seg: number) => Math.round(seg * 1000) / 1000;

export interface PedacoDaPrevia extends Intervalo {
  /** Quanto a imagem anda: no instante t aparece t + atraso. */
  atrasoMs: number;
  alvo: AlvoDaParte;
}

/** O que o próximo bruto corrige sozinho, na forma que a prévia lê: os degraus e a live inteira. */
export const doProximoBruto = (medida?: SincroniaMedida): AutomaticaDaPrevia[] =>
  medida?.proximo_bruto?.map((p) => ({ camada: 'webcam', atraso_ms: p.atraso_ms, trechos: [p] })) ?? [];

/** O mesmo que `planejar_trecho` no backend: a parte vence, e o resto é da automática. */
export function pedacosDaPrevia(
  partes: ParteDaSincronia[],
  automaticas: AutomaticaDaPrevia[],
  ajusteInteiroMs: number,
): PedacoDaPrevia[] {
  const aMao = partes.map((p) => ({
    inicio_seg: p.inicio_seg,
    fim_seg: p.fim_seg,
    atrasoMs: p.atraso_ms - ajusteInteiroMs,
    alvo: p.atraso_ms ? p.alvo : ('imagem' as const),
  }));
  // Com ajuste do corte inteiro, o bruto não aplica a automática (RN-56).
  const daMedida = ajusteInteiroMs
    ? []
    : automaticas.flatMap((a) =>
        a.trechos.flatMap((t) => tirarPartes(t, partes)).map((t) => ({ ...t, atrasoMs: a.atraso_ms, alvo: a.camada })),
      );
  return emOrdem([...aMao, ...daMedida].filter((p) => p.atrasoMs !== 0));
}

function tirarPartes(trecho: Intervalo, partes: ParteDaSincronia[]): Intervalo[] {
  const sobras: Intervalo[] = [];
  let cursor = trecho.inicio_seg;
  for (const parte of emOrdem(partes).filter((p) => cruzam(p, trecho))) {
    sobras.push({ inicio_seg: cursor, fim_seg: parte.inicio_seg });
    cursor = parte.fim_seg;
  }
  sobras.push({ inicio_seg: cursor, fim_seg: trecho.fim_seg });
  return sobras.filter((s) => s.fim_seg > s.inicio_seg);
}

export type GestoDaAutomatica = 'aceitar' | 'mudar' | 'desligar' | 'desligar_o_resto';

export interface SituacaoDaAutomatica {
  texto: string;
  gestos: GestoDaAutomatica[];
}

/** O que o bruto faz com um atraso que a medida achou, e o que o operador pode responder. */
export function situacaoDaAutomatica(
  automatica: ParteAutomatica,
  partes: ParteDaSincronia[],
  ajusteInteiroMs: number,
): SituacaoDaAutomatica {
  const semCorrecao = (texto: string): SituacaoDaAutomatica => ({ texto, gestos: ['aceitar', 'mudar'] });
  if (partes.some((p) => cruzam(p, ondeAge(automatica)))) {
    const segue = automatica.camada === 'webcam' && !ajusteInteiroMs && partesDoResto(automatica, partes).length > 0;
    return segue
      ? { texto: 'Fora da parte à mão, o bruto segue corrigindo o resto do trecho.', gestos: ['desligar_o_resto'] }
      : { texto: 'Vale a parte ajustada à mão.', gestos: [] };
  }
  if (automatica.camada === 'tela') {
    return semCorrecao('O bruto não corrige: na tela, o atraso pode ser do próprio vídeo exibido.');
  }
  if (ajusteInteiroMs) return semCorrecao('O bruto não corrige: o corte inteiro já tem ajuste à mão.');
  if (!automatica.trechos.length) {
    const antesDaLive = automatica.inicio_seg + automatica.atraso_ms / 1000 < 0;
    return semCorrecao(
      antesDaLive
        ? 'O bruto não corrige: não há imagem de antes do começo da live.'
        : 'O bruto não corrige: o que falta ali é pouco, ou o trecho saiu do corte.',
    );
  }
  return {
    texto: automatica.no_bruto ? 'O bruto já corrige.' : 'O próximo bruto corrige.',
    gestos: ['mudar', 'desligar'],
  };
}

/** O que sobra da automática em volta das partes à mão, já como partes desligadas. */
function partesDoResto(a: ParteAutomatica, partes: ParteDaSincronia[]): ParteDaSincronia[] {
  return a.trechos
    .flatMap((t) => tirarPartes(t, partes))
    .filter((r) => r.fim_seg - r.inicio_seg >= DURACAO_MINIMA_SEG)
    .map((r) => ({ ...r, atraso_ms: 0, alvo: a.camada }));
}

/** As partes que o gesto cria. */
export function partesDoGesto(
  gesto: GestoDaAutomatica,
  a: ParteAutomatica,
  partes: ParteDaSincronia[],
): ParteDaSincronia[] {
  if (gesto === 'desligar_o_resto') return partesDoResto(a, partes);
  const { inicio_seg, fim_seg } = ondeAge(a);
  return [{ inicio_seg, fim_seg, atraso_ms: gesto === 'desligar' ? 0 : a.atraso_ms, alvo: a.camada }];
}

/** Onde a correção automática age: os trechos inteiros; sem eles, só o que foi medido. */
function ondeAge(a: ParteAutomatica): Intervalo {
  if (!a.trechos.length) return a;
  return {
    inicio_seg: Math.min(...a.trechos.map((t) => t.inicio_seg)),
    fim_seg: Math.max(...a.trechos.map((t) => t.fim_seg)),
  };
}

/** O valor em palavras: o número sozinho não diz para que lado a imagem está fora. */
export function descreverAtraso(ms: number): string {
  if (ms === 0) return 'Sai como está na live.';
  return ms > 0
    ? `A imagem está ${ms} ms atrasada: o bruto a adianta.`
    : `A imagem está ${-ms} ms adiantada: o bruto a atrasa.`;
}

/** O que está nos campos da parte. O que ainda não cabe fica só neles. */
export type Rascunho = { inicio: string; fim: string; ms: string };

export const rascunhoDe = (p: ParteDaSincronia): Rascunho => ({
  inicio: segParaHms(p.inicio_seg, true),
  fim: segParaHms(p.fim_seg, true),
  ms: String(p.atraso_ms),
});

/** A parte escrita nos campos, ou o que falta para dar para ler. */
export function lerRascunho(r: Rascunho, alvo: AlvoDaParte): ParteDaSincronia | string {
  if (!validarHms(r.inicio) || !validarHms(r.fim)) return 'Escreva o tempo como 00:12:30.';
  if (!/^[+-]?\d{1,5}$/.test(r.ms.trim())) return 'Escreva o ajuste em milissegundos, como 700 ou -300.';
  return { inicio_seg: hmsParaSeg(r.inicio), fim_seg: hmsParaSeg(r.fim), atraso_ms: Number(r.ms), alvo };
}

/** Os campos já dizem esta parte? Então não se reescrevem: "00:00:12.5" viraria
 *  "00:00:12.500" no meio da digitação. */
export function rascunhoDiz(r: Rascunho, parte: ParteDaSincronia): boolean {
  const lida = lerRascunho(r, parte.alvo);
  return (
    typeof lida !== 'string' &&
    lida.inicio_seg === parte.inicio_seg &&
    lida.fim_seg === parte.fim_seg &&
    lida.atraso_ms === parte.atraso_ms
  );
}

export type WebcamAtrasada = Schema<'WebcamAtrasada'>;

/**
 * Onde a webcam atrasou a live inteira e o operador não respondeu. Ajustar ou deixar como
 * está cria uma parte, e o que ela cobre sai daqui; o ajuste do corte inteiro também responde.
 */
export function webcamSemResposta(
  medida: Pick<SincroniaMedida, 'webcam_atrasada'> | undefined,
  partes: ParteDaSincronia[],
  ajusteInteiroMs: number,
): WebcamAtrasada[] {
  if (ajusteInteiroMs) return [];
  return (medida?.webcam_atrasada ?? [])
    .flatMap((atrasada) => tirarPartes(atrasada, partes).map((livre) => ({ ...atrasada, ...livre })))
    .filter((a) => a.fim_seg - a.inicio_seg >= DURACAO_MINIMA_SEG);
}

/** As partes da resposta: com o atraso corrigido, ou só com o degrau, que o bruto tira de todo jeito. */
export const partesDaWebcam = (atrasadas: WebcamAtrasada[], corrigir: boolean): ParteDaSincronia[] =>
  atrasadas.map((a) => ({
    inicio_seg: arredondar(a.inicio_seg),
    fim_seg: arredondar(a.fim_seg),
    atraso_ms: a.ja_corrige_ms + (corrigir ? a.atraso_ms : 0),
    alvo: 'webcam',
  }));

/** O medido leva até uns 130 ms de erro: o décimo é o que ele aguenta dizer. */
export const cercaDe = (ms: number) => `cerca de ${(Math.abs(ms) / 1000).toFixed(1).replace('.', ',')} s`;
export const ladoDaVoz = (ms: number) => `${ms > 0 ? 'depois' : 'antes'} da voz`;
export const dizerAtrasoDaWebcam = (ms: number) => `${cercaDe(ms)} ${ms > 0 ? 'atrasada' : 'adiantada'}`;

/** O mesmo mínimo do backend (`domain/compartilhado/atraso_da_webcam.py`). */
export const LIVE_INTEIRA_MINIMO_MS = 300;

export type RespostaDoApp = 'ja_corrigiu' | 'corrige' | 'pouco' | 'nao_corrige';

/** O que o app faz com a live inteira atrasada (RN-56). Quem decide é o backend, em `proximo_bruto`. */
export function respostaDoApp(
  medida: Pick<SincroniaMedida, 'proximo_bruto' | 'bruto_corrigido'> | undefined,
  atrasadas: WebcamAtrasada[],
): RespostaDoApp {
  const corrige = atrasadas.some((a) =>
    medida?.proximo_bruto?.some((p) => cruzam(p, a) && p.atraso_ms === a.atraso_ms + a.ja_corrige_ms),
  );
  if (corrige) return medida?.bruto_corrigido ? 'ja_corrigiu' : 'corrige';
  // No vídeo montado o atraso pode ser grande, e a emenda não o corrige (RN-69).
  return atrasadas.every((a) => Math.abs(a.atraso_ms) < LIVE_INTEIRA_MINIMO_MS) ? 'pouco' : 'nao_corrige';
}
