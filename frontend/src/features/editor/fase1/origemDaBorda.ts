import type { Desvio } from '@/types/models';
import { janelaDo, type JanelaDoTrecho } from './janelaDoTrecho';

// D-1091 (E3 da D-1082): o que a linha do tempo diz de cada trecho que sai.
//
// Três casos além do "fica" (o resto do corte):
// - `ia`: a borda é a que a rodada da IA deu;
// - `voce`: a borda é do operador, porque ele a mexeu ou marcou o trecho à mão;
// - `dentro`: o trecho cabe inteiro dentro de outro e conta uma vez, porque o
//   render funde os sobrepostos (`mesclar_desvios_sobrepostos`).
//
// A origem não é campo novo: sai do carimbo que a rodada grava no desvio
// (`rodada` e `borda_da_rodada`, `domain/corte/riscados.py:carimbar_rodada`).

export type ClasseDoTrecho = 'ia' | 'voce' | 'dentro';

/** O texto da legenda de cada caso, na ordem em que ela os mostra. */
export const ROTULO_DO_TRECHO: Record<ClasseDoTrecho, string> = {
  ia: 'sai, pela IA',
  voce: 'sai, ajustado por você',
  dentro: 'dentro de outro (conta uma vez)',
};

/**
 * D-1150 (E-069 H-17, DIRECAO §3.3): o que sai leva um VÉU por cima; o que fica fica
 * aceso, sem véu. D-1272: o véu é LISO, o `--cc-veu` pela metade numa camada só. A
 * hachura diagonal riscava a onda a cada 7 px e o olho lia as listras no lugar dos picos.
 * O véu fica atrás da onda: quem diz que o pedaço sai é ele, a borda e a cor da onda
 * (`ondaPorEstado.ts`), e a forma dela continua inteira.
 */
export const VEU_DO_TRECHO =
  'linear-gradient(color-mix(in oklab, var(--cc-veu) 50%, transparent), color-mix(in oklab, var(--cc-veu) 50%, transparent))';

/**
 * Como cada caso se desenha, na onda e no quadradinho da legenda (a mesma
 * fonte, para não divergirem). Todo trecho que sai leva o véu; a origem vai na BORDA
 * (§7.3): o fio neutro é da IA, o íris é seu. Por baixo do véu o preenchimento segue a
 * cor da categoria, que liga a barra ao badge do card (D-515). O trecho de dentro é uma
 * faixa mais baixa, por cima do que o contém.
 *
 * D-1272: a borda tem 1 px nos dois casos, porque é ela que marca o limite no tempo e,
 * grossa, tapava a onda bem onde se mira. O fio da IA é o `--cc-fio-campo`, o fio que já
 * dá 3:1 sobre o fundo (§3.4). Para "você" não depender só da cor, o seu trecho leva
 * também um friso íris de 2 px no TOPO (`boxShadow`), que não encosta no limite.
 */
export const ESTILO_DO_TRECHO: Record<
  ClasseDoTrecho,
  { border: string; boxShadow: string; top: string; height: string; zIndex: string; backgroundImage: string }
> = {
  ia: {
    border: '1px solid var(--cc-fio-campo)',
    boxShadow: 'none',
    top: '0%',
    height: '100%',
    zIndex: '1',
    backgroundImage: VEU_DO_TRECHO,
  },
  voce: {
    border: '1px solid var(--cc-iris)',
    boxShadow: 'inset 0 2px 0 var(--cc-iris)',
    top: '0%',
    height: '100%',
    zIndex: '1',
    backgroundImage: VEU_DO_TRECHO,
  },
  dentro: { border: 'none', boxShadow: 'none', top: '30%', height: '40%', zIndex: '2', backgroundImage: VEU_DO_TRECHO },
};

/** A mesma folga de `_TOLERANCIA_BORDA_SEG` (riscados.py): o milissegundo do hms. */
const TOLERANCIA_DA_BORDA_SEG = 0.002;

/**
 * A borda é do operador? Espelha `_intacta` (riscados.py): com o carimbo, a borda
 * que saiu da que a rodada deu é dele. Sem carimbo (análise inicial, importação),
 * só o trecho marcado à mão é dele.
 */
export function bordaAjustadaPorVoce(desvio: Desvio): boolean {
  const borda = desvio.borda_da_rodada;
  if (desvio.rodada == null || !borda) return desvio.origem === 'manual';
  const { inicio, fim } = janelaDo(desvio);
  return (
    Math.abs(inicio - borda[0]) > TOLERANCIA_DA_BORDA_SEG ||
    Math.abs(fim - borda[1]) > TOLERANCIA_DA_BORDA_SEG
  );
}

/**
 * A classe de cada trecho, na ordem da lista. Dois trechos iguais: o primeiro
 * conta e o segundo fica "dentro", senão os dois se anulariam. `janelas` evita
 * converter de novo quem já as tem (a agulha, que pergunta a cada quadro).
 */
export function classificarTrechos(
  desvios: readonly Desvio[],
  janelas: readonly JanelaDoTrecho[] = desvios.map(janelaDo),
): ClasseDoTrecho[] {
  return desvios.map((desvio, i) => {
    const { inicio, fim } = janelas[i];
    const dentro = janelas.some((outra, j) => {
      if (j === i || outra.inicio > inicio || outra.fim < fim) return false;
      const igual = outra.inicio === inicio && outra.fim === fim;
      return !igual || j < i;
    });
    if (dentro) return 'dentro';
    return bordaAjustadaPorVoce(desvio) ? 'voce' : 'ia';
  });
}
