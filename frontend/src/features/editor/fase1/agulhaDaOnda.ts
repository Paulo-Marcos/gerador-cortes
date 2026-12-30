import type { Desvio } from '@/types/models';
import { segParaMmSs } from '../timeUtils';
import { janelaDo, type JanelaDoTrecho } from './janelaDoTrecho';
import { classificarTrechos, ESTILO_DO_TRECHO } from './origemDaBorda';

// D-1150 (E-069 H-17) · a agulha da linha do tempo e o trecho sob ela (DIRECAO §3.3, §7.3).
//
// A agulha é "onde estou": traço claro (`--cc-foco`) e um rótulo na mesma tinta
// com o tempo no corte. D-1289: instrumento de precisão é neutro, reto e sem brilho.
//
// Tudo aqui vive dentro do shadow DOM do wavesurfer, onde as classes do Tailwind não
// chegam: o estilo vai pelo `style` do elemento, só com variáveis `--cc-*` (elas
// atravessam o shadow DOM por herança).

/** O seletor que o painel usa para saber se o cursor já tem a agulha (mantido do ponto antigo). */
export const ATRIBUTO_DA_AGULHA = 'data-playhead-dot';

/** A cor do traço da agulha, lida do token ao vivo (claro ou escuro). */
export const TOKEN_DA_AGULHA = '--cc-foco';

const ESTILO_DO_ROTULO = [
  'position:absolute',
  'left:50%',
  'top:2px',
  'transform:translateX(-50%)',
  'padding:0 6px',
  'border-radius:4px',
  'background:var(--cc-foco)',
  'color:var(--cc-bg)',
  'font:600 11px/16px var(--font-mono)',
  'font-variant-numeric:tabular-nums',
  'white-space:nowrap',
  'pointer-events:none',
  'z-index:6',
].join(';');

/** O rótulo da agulha: uma etiqueta presa ao topo do cursor. */
export function criarRotuloDaAgulha(): HTMLElement {
  const rotulo = document.createElement('span');
  rotulo.setAttribute(ATRIBUTO_DA_AGULHA, '1');
  rotulo.setAttribute('aria-hidden', 'true');
  rotulo.style.cssText = ESTILO_DO_ROTULO;
  return rotulo;
}

/** Põe o rótulo no cursor que ainda não o tem: cada onda nova traz um cursor novo. */
export function garantirRotuloDaAgulha(cursor: HTMLElement) {
  if (cursor.querySelector(`[${ATRIBUTO_DA_AGULHA}]`)) return;
  cursor.style.overflow = 'visible';
  cursor.appendChild(criarRotuloDaAgulha());
}

/** O texto do rótulo: o tempo dentro do corte, em m:ss (nunca negativo). */
export function textoDaAgulha(tempoSeg: number, inicioSeg: number): string {
  return segParaMmSs(Math.max(0, tempoSeg - inicioSeg));
}

/** Escreve o tempo no rótulo só quando ele muda: o painel chama isto a cada quadro. */
export function atualizarRotuloDaAgulha(cursor: HTMLElement, texto: string) {
  const rotulo = cursor.querySelector<HTMLElement>(`[${ATRIBUTO_DA_AGULHA}]`);
  if (rotulo && rotulo.textContent !== texto) rotulo.textContent = texto;
}

// O painel pergunta a cada quadro e a lista do corte nunca é alterada no lugar (cada
// edição traz outra): janelas e camadas se calculam uma vez por lista.
type Camada = JanelaDoTrecho & { altura: number };
const camadasPorLista = new WeakMap<readonly Desvio[], Camada[]>();

function camadasDe(desvios: readonly Desvio[]): Camada[] {
  let camadas = camadasPorLista.get(desvios);
  if (!camadas) {
    const janelas = desvios.map(janelaDo);
    const classes = classificarTrechos(desvios, janelas);
    camadas = janelas.map((janela, i) => ({ ...janela, altura: Number(ESTILO_DO_TRECHO[classes[i]].zIndex) }));
    camadasPorLista.set(desvios, camadas);
  }
  return camadas;
}

/**
 * O trecho que sai sob a agulha, pelo índice na lista; -1 quando ela está no que fica.
 *
 * D-1238: vale o que a onda desenha por cima, até onde o CSS decide quem fica por cima:
 * primeiro o de `z-index` maior (`ESTILO_DO_TRECHO`, a mesma fonte do desenho), que é a
 * faixa "dentro" sobre o trecho inteiro. Num empate de `z-index` (dois que se cruzam, ou
 * três níveis em que dois são "dentro"), quem fica por cima é a ordem dos nós no DOM, e
 * o wavesurfer reanexa cada região quando ela volta à tela na rolagem: nenhuma regra
 * sobre a lista acompanha isso. Aí vale o mais curto, o motivo mais específico daquele
 * instante; entre dois iguais, o segundo, que é o "de dentro" de `classificarTrechos`.
 * A legenda (`trechoEm`) e o salto (`findDesvioAtTime`) usam esta mesma escolha.
 */
export function trechoSobAgulha(desvios: readonly Desvio[], tempoSeg: number): number {
  let achado = -1;
  let melhor: Camada | null = null;
  camadasDe(desvios).forEach((camada, indice) => {
    if (tempoSeg < camada.inicio || tempoSeg >= camada.fim) return;
    if (melhor && !ficaPorCima(camada, melhor)) return;
    achado = indice;
    melhor = camada;
  });
  return achado;
}

/** `a` (que vem depois na lista) toma o lugar de `b`? Altura maior; empatada, o mais curto. */
function ficaPorCima(a: Camada, b: Camada): boolean {
  if (a.altura !== b.altura) return a.altura > b.altura;
  return a.fim - a.inicio <= b.fim - b.inicio;
}

/**
 * O contorno do trecho sob a agulha (§7.3: `cc-aviso`). D-1272: 1 px, recuado 1 px, cai
 * exatamente sobre a borda de origem e troca a cor dela; não engrossa a beirada.
 */
export const CONTORNO_SOB_AGULHA = '1px solid var(--cc-aviso)';

type RegiaoComElemento = { id: string; element?: HTMLElement | null };

/** Acende o contorno no trecho sob a agulha e apaga no resto. */
export function marcarSobAgulha(regioes: readonly RegiaoComElemento[], indice: number) {
  for (const regiao of regioes) {
    if (!regiao.id.startsWith('desvio-') || !regiao.element) continue;
    const sob = regiao.id === `desvio-${indice}`;
    regiao.element.toggleAttribute('data-sob-agulha', sob);
    regiao.element.style.outline = sob ? CONTORNO_SOB_AGULHA : '';
    regiao.element.style.outlineOffset = sob ? '-1px' : '';
  }
}
