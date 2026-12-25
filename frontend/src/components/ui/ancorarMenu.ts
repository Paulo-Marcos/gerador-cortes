// O menu "⋯" abre na CAMADA DO TOPO do navegador (`popover`), presa ao gatilho. Antes ele era
// `absolute` dentro da linha, e todo ancestral com `overflow` (o painel da live, a lista que rola
// de lado) o recortava: nas últimas linhas, os itens só apareciam rolando.
//
// Popover, e não portal: o painel continua filho do menu no DOM, então o teclado, o clique fora e
// os tokens do tema seguem valendo como estavam (D-867, D-868, D-1195).

/** Respiro entre o gatilho e o painel, e entre o painel e a borda da janela. */
const FOLGA = 4;
const BORDA = 8;

export type LadoDoMenu = 'left' | 'right';
type Caixa = Pick<DOMRect, 'left' | 'right' | 'top' | 'bottom'>;
type Tamanho = { largura: number; altura: number };

/**
 * Onde o painel cabe inteiro: abaixo do gatilho; se não couber, acima; se nem acima, encostado
 * na borda de baixo. Nunca sai da janela.
 */
export function posicaoDoMenu(gatilho: Caixa, painel: Tamanho, janela: Tamanho, lado: LadoDoMenu) {
  const abaixo = gatilho.bottom + FOLGA;
  const acima = gatilho.top - FOLGA - painel.altura;
  const ultimoTopo = janela.altura - BORDA - painel.altura;
  const topo = abaixo <= ultimoTopo ? abaixo : acima >= BORDA ? acima : Math.max(BORDA, ultimoTopo);

  const esquerda = lado === 'right' ? gatilho.right - painel.largura : gatilho.left;
  const ultimaEsquerda = janela.largura - BORDA - painel.largura;
  return { topo, esquerda: Math.max(BORDA, Math.min(esquerda, ultimaEsquerda)) };
}

/**
 * Põe o painel na camada do topo e o mantém junto do gatilho enquanto a página rola ou muda de
 * tamanho. Devolve quem para de acompanhar. Navegador sem `popover` fica com o `absolute` da classe.
 */
export function ancorarMenu(gatilho: HTMLElement | null, painel: HTMLElement | null, lado: LadoDoMenu): (() => void) | undefined {
  if (!gatilho || !painel?.showPopover) return undefined;
  painel.showPopover();
  const posicionar = () => {
    const { topo, esquerda } = posicaoDoMenu(
      gatilho.getBoundingClientRect(),
      { largura: painel.offsetWidth, altura: painel.offsetHeight },
      { largura: window.innerWidth, altura: window.innerHeight },
      lado,
    );
    Object.assign(painel.style, { position: 'fixed', inset: 'auto', top: `${topo}px`, left: `${esquerda}px` });
  };
  posicionar();
  // `capture`: a rolagem é de um contêiner da tela, e `scroll` não borbulha.
  window.addEventListener('scroll', posicionar, true);
  window.addEventListener('resize', posicionar);
  return () => {
    window.removeEventListener('scroll', posicionar, true);
    window.removeEventListener('resize', posicionar);
  };
}
