import type WaveSurfer from 'wavesurfer.js';
import RegionsPlugin from 'wavesurfer.js/dist/plugins/regions.esm.js';

/** O que o plugin guarda em cada região e não publica nos tipos. */
interface PorDentroDaRegiao {
  wavesurfer: Pick<WaveSurfer, 'getWrapper' | 'getDecodedData' | 'getScroll' | 'on'>;
  _onUpdate: (dx: number, lado?: 'start' | 'end', inicio?: number, rolarPara?: string) => void;
}

/**
 * Cria o plugin de regiões da onda, com as regiões presas ao mouse.
 *
 * Desde a versão 8, a região na mão também anda com a rolagem da onda: segurar a borda além da
 * vista a faz crescer sozinha, e tocar com a borda na mão soma ao trecho cada recentrada da
 * agulha. São segundos a mais removidos do corte sem o operador pedir. Não há opção para
 * desligar, então cada região recebe uma onda que, para ela, nunca rola.
 *
 * Pelo mesmo motivo a borda não rola a onda: rolando, ela sairia de baixo do mouse.
 */
export function criarRegioes() {
  const regioes = RegionsPlugin.create();
  regioes.on('region-initialized', (regiao) => {
    // Nomes internos do plugin: se um dia mudarem, o teste do arrasto acusa.
    const interna = regiao as unknown as PorDentroDaRegiao;
    const { wavesurfer: onda, _onUpdate: atualizar } = interna;
    interna.wavesurfer = {
      getWrapper: () => onda.getWrapper(),
      getDecodedData: () => onda.getDecodedData(),
      getScroll: () => 0,
      on: () => () => undefined,
    };
    interna._onUpdate = (dx, lado, inicio, rolarPara) =>
      atualizar.call(regiao, dx, lado, inicio, lado ? 'none' : rolarPara);
  });
  return regioes;
}
