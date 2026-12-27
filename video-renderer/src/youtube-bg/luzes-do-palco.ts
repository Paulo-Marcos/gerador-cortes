/**
 * As luzes do palco limpo, pela marca do corte (D-1343, RN-79).
 *
 * O palco é um grafite com duas luzes: uma embaixo à esquerda, outra em cima à
 * direita. Quem escolhe a cor delas é o MESMO par de marcas que escolhe a
 * moldura da capa (Fire e Leitura): quem clica numa capa em brasa cai num vídeo
 * com a mesma luz. Fire + Leitura não ganha uma quarta cor: acende uma de cada.
 *
 * A tabela mora só aqui. O backend manda as marcas, não as cores, e a prévia do
 * editor lê este módulo pela porta pública — render e tela não têm como divergir.
 */
export interface MarcasDoCorte {
  fire: boolean;
  leitura: boolean;
}

export interface LuzesDoPalco {
  /** Canais RGB ("r,g,b"): o fundo aplica a própria opacidade. */
  embaixo: string;
  emCima: string;
  /** O acento dos textos e traços: papel da placa, cards, selo da capa. */
  acento: string;
}

const BRASA = "255,84,44";
const ACENTO_DA_BRASA = "#FF7A45";

const NORMAL: LuzesDoPalco = { embaixo: "46,196,140", emCima: "38,132,150", acento: "#45D6A0" };
const FIRE: LuzesDoPalco = { embaixo: BRASA, emCima: "255,168,38", acento: ACENTO_DA_BRASA };
const LEITURA: LuzesDoPalco = { embaixo: "64,120,255", emCima: "88,196,255", acento: "#6FB4FF" };
const FIRE_E_LEITURA: LuzesDoPalco = { embaixo: BRASA, emCima: "64,130,255", acento: ACENTO_DA_BRASA };

/** As luzes do corte; sem marcas (a tela de Canais, um props antigo) vale o normal. */
export function luzesDoCorte(marcas?: MarcasDoCorte | null): LuzesDoPalco {
  if (marcas?.fire) return marcas.leitura ? FIRE_E_LEITURA : FIRE;
  return marcas?.leitura ? LEITURA : NORMAL;
}
