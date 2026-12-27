import { CORES_DA_LEGENDA, FONTES_DA_LEGENDA } from './LegendaPrevia';
import { resumoDaAparenciaPadrao, temAparenciaPropria } from './ganchoDoShort';
import { lugarEfetivo, temLugarProprio } from './previaLegenda';
import type { ShortSugerido } from './shortsApi';

// O que vale no corte, dito em palavras, e por que um trecho não o segue.

/** Por que o editor de palco não abre num corte sem trecho. */
export const SEM_TRECHO = 'Crie um trecho antes: o palco é montado sobre o quadro dele.';

export type LegendaDoPreset = {
  legenda_cor?: string;
  legenda_fonte?: string;
  legenda_x?: number;
  legenda_y?: number;
  legenda_largura?: number;
};

const semParenteses = (texto: string) => texto.replace(/\s*[(—].*$/, '');

export interface ResumoDaLegenda {
  /** Hex da palavra que está sendo dita. Vazio = a cor do canal. */
  cor: string;
  texto: string;
  /** O palco decide alguma parte dela; senão, é toda a do canal. */
  doPalco: boolean;
}

export function resumoDaLegenda(palco: LegendaDoPreset | undefined): ResumoDaLegenda {
  const cor = palco?.legenda_cor ?? '';
  const nomeDaCor = CORES_DA_LEGENDA.find((c) => c.hex === cor)?.nome ?? cor;
  const fonte = FONTES_DA_LEGENDA.find((f) => f.familia === (palco?.legenda_fonte ?? ''))?.nome ?? '';
  const lugar = lugarEfetivo(null, {
    x: palco?.legenda_x,
    y: palco?.legenda_y,
    largura: palco?.legenda_largura,
  });
  return {
    cor,
    doPalco: Boolean(
      cor || palco?.legenda_fonte || palco?.legenda_x || palco?.legenda_y || palco?.legenda_largura,
    ),
    texto: [
      cor ? semParenteses(nomeDaCor) : 'cor do canal',
      palco?.legenda_fonte ? semParenteses(fonte) : 'fonte do canal',
      `base a ${Math.round(lugar.y)}%`,
    ].join(' · '),
  };
}

export const resumoDoGancho = (payload: Parameters<typeof resumoDaAparenciaPadrao>[0]) =>
  resumoDaAparenciaPadrao(payload)
    .replace(/\s*\(padrão\)/, '')
    .replace('.', ',')
    .replace(/s$/, ' s');

/** De onde saem as janelas do palco: dele mesmo, ou das regiões marcadas no corte. */
export function origemDasJanelas(recortesDoPalco: object | undefined, origemNoCorte: string | undefined) {
  if (temItens(recortesDoPalco)) return 'janelas recortadas no palco';
  return origemNoCorte === 'nenhuma' ? 'nenhuma janela marcada' : 'janelas marcadas no corte';
}

const temItens = (mapa: object | null | undefined) => Object.keys(mapa ?? {}).length > 0;

/**
 * O que o trecho decidiu por conta própria, na ordem das linhas do bloco.
 *
 * Os campos são os de `_tem_palco_proprio` e `_tem_aparencia_propria`, em
 * `backend/app/services/palco_shorts.py`: é por eles que o servidor conta quem não segue.
 */
export function porQueFoge(short: ShortSugerido, padroes: { palco: boolean; gancho: boolean }): string[] {
  const doPalco: [string, boolean][] = [
    ['palco', Boolean(short.arranjo_palco || short.janela_cheia)],
    ['tamanho das janelas', temItens(short.ajustes_palco)],
    ['recortes', Boolean(short.palco_preset) || temItens(short.recortes_palco)],
    ['fundo', Boolean(short.fundo_editorial)],
    ['cor da legenda', Boolean(short.legenda_cor)],
    ['fonte da legenda', Boolean(short.legenda_fonte)],
    ['lugar da legenda', temLugarProprio(short)],
  ];
  const motivos = [
    ...(padroes.palco ? doPalco : []),
    ...(padroes.gancho ? [['gancho', temAparenciaPropria(short)] as const] : []),
  ];
  return motivos.filter(([, foge]) => foge).map(([motivo]) => motivo);
}
