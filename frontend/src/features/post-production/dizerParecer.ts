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
  /** O primeiro suspeito é o lugar do recorte da webcam. */
  conferirLayout?: boolean;
}

const decidir = (texto: string, regerar = false): ParecerDito => ({ texto, tom: 'aviso', pedeDecisao: true, regerar });
const informar = (texto: string): ParecerDito => ({ texto, tom: 'neutro', pedeDecisao: false, regerar: false });

/** "No tempo" só sai daqui com a medição do próprio bruto; a medida da live não o sustenta. */
export function dizerParecer(parecer: ParecerDaSincronia): ParecerDito {
  const { base, medicao } = parecer;
  // O acerto à mão que falta no bruto vence: a medição é do vídeo sem ele.
  if (!medicao || base === 'a_mao_pendente') return dizerABase(parecer);
  if (base === 'corrigido') return dizerOCorrigido(parecer, medicao);
  return dizerAMedicao(parecer, medicao);
}

function dizerABase({ base, atraso_ms: ms, falta_de_sinal: falta }: ParecerDaSincronia): ParecerDito {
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
      return dizerAFaltaDeSinal(falta);
    case 'sem_atraso':
      return informar('A medida da live não achou atraso neste corte. O bruto em si não foi medido.');
  }
}

const emTrechos = (comRosto: number, medidos: number) => `${comRosto} de ${medidos} trechos medidos`;

/** O motivo que os números da medida sustentam. Onde eles não decidem, a frase diz "pode". */
function dizerAFaltaDeSinal(falta: ParecerDaSincronia['falta_de_sinal']): ParecerDito {
  const naoSei = 'Não sei se este bruto está no tempo';
  if (!falta) return informar(`${naoSei}: na live, não deu para comparar a boca com a voz.`);
  if (falta.webcam_da_live_mudou) {
    return decidir(`${naoSei}: a webcam da live mudou de lugar no layout depois da medida. Regerar o bruto mede a live de novo.`, true);
  }
  const trechos = emTrechos(falta.janelas_com_rosto, falta.janelas_medidas);
  switch (falta.motivo) {
    case 'live_curta':
      return informar(`${naoSei}: a live é curta demais para a medida, que precisa de uns 12 minutos.`);
    case 'pouco_rosto': {
      const achei = `${naoSei}: na live, só achei rosto no lugar da webcam em ${trechos}.`;
      return falta.corte_tem_outro_lugar
        ? { ...decidir(`${achei} Neste corte a webcam está em outro lugar, e é nele que o bruto é medido.`), conferirLayout: true }
        : { ...decidir(`${achei} Confira se o recorte da webcam, no padrão do Projeto, está sobre a câmera.`), conferirLayout: true };
    }
    case 'sem_par':
      return informar(`${naoSei}: na live, achei rosto em ${trechos}, mas a boca não casou com a voz. Pode ser pouca fala de quem aparece, ou um atraso maior que 1,5 s, que a medida não alcança.`);
    case 'instavel':
      return informar(`${naoSei}: na live, a medida viu sinal de atraso, mas ele não se sustentou.`);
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
      if (!daBase.regerar) return decidir(fora);
      return decidir(`${fora} Regerar o bruto ${parecer.base === 'sem_sinal' ? 'mede a live de novo' : 'corrige'}.`, true);
    }
    case 'nao_deu': {
      const { motivo, conferirLayout } = explicarANaoMedicao(medicao);
      const naoDeu = `Não deu para medir este bruto: ${motivo}.`;
      // A medição que parou no meio não traz nada de novo: vale o que a live mostrou.
      if (daBase.conferirLayout && medicao.interrompida) return { ...daBase, texto: `${daBase.texto} ${naoDeu}` };
      // Sem rosto na live nem no bruto: o recorte segue sendo o suspeito, e ninguém pediu esta medição.
      if (daBase.conferirLayout && !daBase.regerar && conferirLayout) return { ...decidir(naoDeu), conferirLayout };
      // O que a live mostrou segue valendo, e regerar também. O "não sei" dela, não: a medição é mais nova.
      return daBase.pedeDecisao && (daBase.regerar || parecer.base !== 'sem_sinal')
        ? { ...daBase, texto: `${daBase.texto} ${naoDeu}`, conferirLayout }
        : { ...informar(`${aMao}${naoDeu}`), conferirLayout };
    }
  }
}

/** O mesmo mínimo do backend (`domain/projeto/conferencia_do_bruto.py`). */
const JANELAS_MINIMAS = 9;

function explicarANaoMedicao({ interrompida, janelas_com_rosto: comRosto, janelas_medidas: medidas }: Medicao) {
  if (interrompida || comRosto === null || !medidas) return { motivo: porQueNaoDeu(interrompida), conferirLayout: false };
  const trechos = emTrechos(comRosto, medidas);
  return comRosto < JANELAS_MINIMAS
    ? { motivo: `só achei rosto no lugar da webcam em ${trechos}`, conferirLayout: true }
    : { motivo: `achei rosto em ${trechos}, mas a boca não casou com a voz`, conferirLayout: false };
}
