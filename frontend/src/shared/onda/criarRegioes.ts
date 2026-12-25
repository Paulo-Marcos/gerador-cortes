import type WaveSurfer from 'wavesurfer.js';
import RegionsPlugin from 'wavesurfer.js/dist/plugins/regions.esm.js';

/**
 * Cria o plugin de regiões da onda, com as regiões presas ao mouse.
 *
 * Desde a versão 8, a região na mão também anda com a rolagem da onda: segurar a borda além da
 * vista a faz crescer sozinha, e tocar com a borda na mão soma ao trecho cada recentrada da
 * agulha. São segundos a mais removidos do corte sem o operador pedir. Não há opção para
 * desligar, então cada região recebe uma onda que, para ela, nunca rola.
 */
export function criarRegioes() {
  const regioes = RegionsPlugin.create();
  regioes.on('region-initialized', (regiao) => {
    // `wavesurfer` é privado no plugin: se um dia mudar de nome, o teste do arrasto acusa.
    const interna = regiao as unknown as { wavesurfer: Pick<WaveSurfer, 'getWrapper' | 'getScroll' | 'on'> };
    const onda = interna.wavesurfer;
    interna.wavesurfer = { getWrapper: () => onda.getWrapper(), getScroll: () => 0, on: () => () => undefined };
  });
  return regioes;
}
