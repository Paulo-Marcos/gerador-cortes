// D-465: o contrato da camada vertical do short.

// D-565: o titulo-gancho da abertura.
// E UM por short, ancorado no zero.
export interface GanchoShort {
  /** As 4 a 7 palavras que seguram os primeiros segundos. */
  texto: string;
  /** Segundo em que ele sai de cena. */
  ateSeg: number;
  /** D-581: hex da cor. "" = branco. Existe para o gancho nao se confundir
   *  com a legenda, que tambem e texto branco no mesmo quadro. */
  cor?: string;
  /** D-581: como ele se separa do fundo — veu (padrao), caixa, contorno,
   *  sombra ou nenhum. */
  realce?: string;
  /** D-594: familia da fonte. "" = a display do canal. */
  fonte?: string;
  /** D-594: escala do corpo. 1 = o de sempre. */
  tamanho?: number;
  /** D-600: centro horizontal da caixa, em % da largura. 50 = centralizado. */
  x?: number;
  /** D-600: topo da caixa, em % da altura. 18 = o alto da safe zone de sempre. */
  y?: number;
  /** D-600: largura da caixa, em % da largura do quadro. 86 = a de sempre. */
  largura?: number;
}

// D-605: ONDE a legenda senta no quadro.
//
// Tipo proprio, e nao campos soltos em `CamadaShortProps`: os tres viajam
// sempre juntos (sao UM lugar) e ja chegam RESOLVIDOS — o backend sobe a
// cascata trecho > palco padrao do corte > default, e aqui so se desenha.
export interface LugarDaLegenda {
  /** Centro horizontal da caixa, em % da largura. 50 = centralizada. */
  x: number;
  /**
   * A BASE da caixa, em % da altura contada do TOPO. 82 = o alto da safe zone,
   * que era o lugar fixo de sempre.
   *
   * Base, e nao topo: a legenda vira duas ou tres linhas varias vezes por short,
   * e ancorada pela base ela cresce para CIMA — a ultima linha nunca se move. O
   * gancho ancora pelo topo pelo motivo simetrico (texto unico, digitado ao
   * vivo, cresce para baixo).
   */
  y: number;
  /** Largura da caixa, em % da largura do quadro. 80 = a de sempre. */
  largura: number;
}
