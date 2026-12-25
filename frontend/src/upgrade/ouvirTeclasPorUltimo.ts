/**
 * Escuta o teclado DEPOIS de qualquer tela, para `defaultPrevented` dizer a verdade.
 *
 * No `window` os ouvintes rodam na ordem em que se registraram, e a casca monta antes da
 * tela: na Curadoria do Fire ela via o Ctrl+K antes de a tela marcá-lo como tratado, e uma
 * tecla fazia duas coisas. A captura roda antes de todos; nela a casca volta ao fim da fila.
 */
export function ouvirTeclasPorUltimo(aoTeclar: (e: KeyboardEvent) => void): () => void {
  const irParaOFim = () => {
    window.removeEventListener('keydown', aoTeclar);
    window.addEventListener('keydown', aoTeclar);
  };
  window.addEventListener('keydown', irParaOFim, true);
  window.addEventListener('keydown', aoTeclar);
  return () => {
    window.removeEventListener('keydown', irParaOFim, true);
    window.removeEventListener('keydown', aoTeclar);
  };
}
