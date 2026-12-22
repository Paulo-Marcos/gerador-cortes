import type { ShortcutSpec } from './shortcutsRegistry';

// Atalhos da Pós (issue 563), fora de `shortcutsRegistry` para o registro caber no
// teto de tamanho de arquivo (D-771). Entram lá por spread, e o detector de
// conflitos os vê como os outros.

export const ATALHOS_DA_POS: readonly ShortcutSpec[] = [
  {
    id: 'pos.toggleRemotion',
    screen: 'pos',
    key: 'r',
    mod: 'ctrl+alt',
    description: 'Alternar preview Remotion (cenas) e video bruto',
    group: 'player',
  },
  // A mesma tecla do Bruto (D-575) e dos shorts (D-581): as telas não coexistem,
  // e quem vem do Bruto já tem o gesto na mão.
  {
    id: 'pos.alternarVelocidade',
    screen: 'pos',
    key: 'u',
    mod: 'ctrl',
    description: 'Alternar 1x <-> velocidade de trabalho',
    group: 'player',
  },
  // As setas andam 3 s; com Shift, a mesma direção anda uma cena. J e K, que
  // seriam o par óbvio, já trocam de CORTE nesta tela: quem os trata é a casca
  // (`upgrade/teclasDaCasca`), por isso não aparecem neste registro.
  {
    id: 'pos.cenaAnterior',
    screen: 'pos',
    key: 'ArrowLeft',
    mod: 'shift',
    description: 'Cena anterior',
    group: 'navegacao',
  },
  {
    id: 'pos.proximaCena',
    screen: 'pos',
    key: 'ArrowRight',
    mod: 'shift',
    description: 'Próxima cena',
    group: 'navegacao',
  },
  {
    id: 'pos.modoFoco',
    screen: 'pos',
    key: 'f',
    mod: 'shift',
    description: 'Modo foco (player e linha do tempo em tela cheia)',
    group: 'edicao',
  },
];
