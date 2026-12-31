// RN-56: o que a Pós diz da sincronia de todo bruto, corrigido pelo app ou não.
import type { Schema } from '@/shared/api';
import { LIVE_INTEIRA_MINIMO_MS, cercaDe, dizerAtrasoDaWebcam, ladoDaVoz } from '@/features/editor/fase1/regrasDaParte';
import { dizerCorrecao, porQueNaoDeu } from './dizerCorrecao';

export type ParecerDaSincronia = Schema<'ParecerDaSincronia'>;
type Medicao = NonNullable<ParecerDaSincronia['medicao']>;

export interface ParecerDito {
  texto: string;
  tom: 'espera' | 'ok' | 'neutro' | 'aviso';
  /** Está fora, ou falta um passo do operador: aparece em destaque até o plano ser validado. */
  pedeDecisao: boolean;
  /** Refazer o bruto muda a sincronia dele. */
  regerar: boolean;
}

const decidir = (texto: string, regerar = false): ParecerDito => ({ texto, tom: 'aviso', pedeDecisao: true, regerar });
const informar = (texto: string): ParecerDito => ({ texto, tom: 'neutro', pedeDecisao: false, regerar: false });

/** "No tempo" só sai daqui com a medição do próprio bruto; a medida da live não o sustenta. */
export function dizerParecer(parecer: ParecerDaSincronia): ParecerDito {
  const { base, medicao } = parecer;
  if (!medicao) return dizerABase(parecer);
  if (base === 'corrigido') return dizerOCorrigido(parecer, medicao);
  return dizerAMedicao(parecer, medicao);
}

function dizerABase({ base, atraso_ms: ms }: ParecerDaSincronia): ParecerDito {
  switch (base) {
    case 'a_mao_pendente':
      return decidir('Você mudou a sincronia à mão depois deste bruto. Regere o bruto para ela valer.', true);
    case 'corrigido':
      return informar(`Corrigi a webcam${ms ? ` em ${cercaDe(ms)}` : ''}, mas não conferi se este bruto ficou no tempo.`);
    case 'a_mao':
      return informar('Vale o seu acerto à mão neste bruto.');
    case 'montado':
      return ms
        ? decidir(`A webcam de uma passagem parece ${dizerAtrasoDaWebcam(ms)}. Em vídeo montado, o app não corrige sozinho.`)
        : informar('Vídeo montado: a webcam sai como veio da montagem, e o app não mede este bruto.');
    case 'antigo':
      return ms
        ? decidir(`Este bruto é de antes da correção automática, e na live a webcam parece ${dizerAtrasoDaWebcam(ms)}. Regerar o bruto corrige.`, true)
        : informar('Este bruto é de antes da correção automática, e não sei se está no tempo.');
    case 'sem_a_correcao':
      return decidir(`Na live, a webcam parece ${dizerAtrasoDaWebcam(ms)}, e este bruto saiu sem a correção. Regerar o bruto corrige.`, true);
    case 'nao_mexeu':
      return decidir(`Na live, a webcam parece ${dizerAtrasoDaWebcam(ms)}. ${porQueNaoMexi(ms)}`);
    case 'sem_medida':
      return informar('Não sei se este bruto está no tempo: a live não tem medida que valha.');
    case 'sem_sinal':
      return informar('Não sei se este bruto está no tempo: na live, não deu para comparar a boca com a voz.');
    case 'sem_atraso':
      return informar('A medida da live não achou atraso neste corte. O bruto em si não foi medido.');
  }
}

const porQueNaoMexi = (ms: number) =>
  Math.abs(ms) < LIVE_INTEIRA_MINIMO_MS ? 'É menos do que corrijo sozinho, e não mexi.' : 'Não consegui corrigir este trecho.';

const TOM_DA_SITUACAO = { conferindo: 'espera', no_tempo: 'ok', fora: 'aviso', nao_deu: 'neutro' } as const;

/** O mesmo texto do aviso em destaque, que já cumpriu o papel e virou esta linha. */
function dizerOCorrigido({ atraso_ms }: ParecerDaSincronia, medicao: Medicao): ParecerDito {
  return { texto: dizerCorrecao({ ...medicao, aplicado_ms: atraso_ms }), tom: TOM_DA_SITUACAO[medicao.situacao], pedeDecisao: false, regerar: false };
}

function dizerAMedicao(parecer: ParecerDaSincronia, medicao: Medicao): ParecerDito {
  const aMao = parecer.base === 'a_mao' ? 'Vale o seu acerto à mão. ' : '';
  const daBase = dizerABase(parecer);
  switch (medicao.situacao) {
    case 'conferindo':
      return { ...informar(`${aMao}Medindo este bruto…`), tom: 'espera' };
    case 'no_tempo':
      return { ...informar(`${aMao}Medi este bruto, e a webcam está no tempo da voz.`), tom: 'ok' };
    case 'fora': {
      const fora = `${aMao}Medi este bruto, e a webcam parece ${cercaDe(medicao.sobra_ms)} ${ladoDaVoz(medicao.sobra_ms)}.`;
      return decidir(daBase.regerar ? `${fora} Regerar o bruto corrige.` : fora, daBase.regerar);
    }
    case 'nao_deu': {
      const naoDeu = `Não deu para medir este bruto: ${porQueNaoDeu(medicao.interrompida)}.`;
      // O que a live já dizia segue valendo.
      return daBase.pedeDecisao ? { ...daBase, texto: `${daBase.texto} ${naoDeu}` } : informar(`${aMao}${naoDeu}`);
    }
  }
}
