import { ESTILO_DO_TRECHO } from './origemDaBorda';
import type { RegiaoDaOnda } from './ondaPorEstado';

// O trecho dentro de outro é uma faixa mais baixa no fundo do que o contém, e a onda, que passa
// na frente, a cobriria. O contorno dela vai por cima da onda, na cor da onda que sai: é a que
// tem 3:1 sobre os dois fundos. É só desenho: não recebe o ponteiro.

const ATRIBUTO = 'data-contornos-de-dentro';
export const BORDA_DE_DENTRO = '1px solid var(--cc-onda-sai)';

const { top, height } = ESTILO_DO_TRECHO.dentro;
const CAMADA = 'position:absolute;inset:0;pointer-events:none;z-index:4';
// Um pixel para fora: por dentro corre o contorno de aviso do trecho sob a agulha.
const CONTORNO = `position:absolute;box-sizing:border-box;top:calc(${top} - 1px);height:calc(${height} + 2px);border:${BORDA_DE_DENTRO}`;

/** O estilo de cada contorno, um por trecho dentro de outro, no eixo da onda. */
export function contornosDeDentro(regioes: readonly RegiaoDaOnda[], duracao: number): string[] {
  return regioes
    .filter(({ element }) => element?.getAttribute('data-trecho') === 'dentro')
    .map(({ start, end }) => `${CONTORNO};left:${(start / duracao) * 100}%;width:${((end - start) / duracao) * 100}%`);
}

/** Põe os contornos na onda. Sem mudança, não toca no DOM: a pintura roda a cada rolagem. */
export function desenharContornosDeDentro(wrapper: HTMLElement, regioes: readonly RegiaoDaOnda[], duracao: number) {
  const estilos = contornosDeDentro(regioes, duracao);
  const chave = estilos.join('|');
  let camada = wrapper.querySelector<HTMLElement>(`[${ATRIBUTO}]`);
  if ((camada?.getAttribute(ATRIBUTO) ?? '') === chave) return;
  if (!camada) {
    camada = document.createElement('div');
    camada.style.cssText = CAMADA;
    wrapper.appendChild(camada);
  }
  camada.setAttribute(ATRIBUTO, chave);
  camada.replaceChildren(
    ...estilos.map((estilo) => {
      const contorno = document.createElement('div');
      contorno.style.cssText = estilo;
      return contorno;
    }),
  );
}
