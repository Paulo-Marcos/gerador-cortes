// RN-56: o bruto novo se mede sozinho, e o que pedia decisão não pode sumir por isso.
import { describe, expect, it } from 'vitest';
import { dizerParecer, type ParecerDaSincronia } from '../dizerParecer';

const semRostoNaLive = (comRostoNoBruto: number, interrompida = false): ParecerDaSincronia => ({
  base: 'sem_sinal', atraso_ms: 0, pode_medir: false, curto_para_medir: false, trecho_seg: 0, trecho_na_live_seg: 1000,
  falta_de_sinal: { motivo: 'pouco_rosto', janelas_com_rosto: 9, janelas_medidas: 160, webcam_da_live_mudou: false, corte_tem_outro_lugar: false },
  medicao: { situacao: 'nao_deu', sobra_ms: 0, interrompida, janelas_com_rosto: comRostoNoBruto, janelas_medidas: 30 },
});

describe('o bruto que se mediu sozinho e não deu', () => {
  it('sem rosto na live nem no bruto, segue em destaque e leva ao layout', () => {
    expect(dizerParecer(semRostoNaLive(2))).toMatchObject({
      texto: 'Não deu para medir este bruto: só achei rosto no lugar da webcam em 2 de 30 trechos medidos.',
      pedeDecisao: true, conferirLayout: true, regerar: false,
    });
  });

  it('a medição que parou no meio não esconde o que a live já mostrava', () => {
    const dito = dizerParecer(semRostoNaLive(0, true));
    expect(dito).toMatchObject({ pedeDecisao: true, conferirLayout: true, regerar: false });
    expect(dito.texto).toContain('em 9 de 160 trechos medidos. Confira se o recorte da webcam');
    expect(dito.texto).toContain('a medição não terminou.');
  });

  it('com rosto no bruto, o recorte está certo e não há o que decidir', () => {
    expect(dizerParecer(semRostoNaLive(20))).toMatchObject({ pedeDecisao: false, conferirLayout: false });
  });
});
