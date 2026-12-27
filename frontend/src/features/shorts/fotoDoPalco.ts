import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import type { PalcoShortPreset } from '@/types/presets';
import { palcoDoShort } from './aplicarPalco';
import type { ShortSugerido } from './shortsApi';
import { usePalcoPadrao } from './useShortsDoCorte';

const PESSOA_EM_JANELA = 'pessoa_em_janela';

const vazio = (valor: unknown) =>
  !valor || (typeof valor === 'object' && Object.keys(valor).length === 0);

/**
 * O tamanho das janelas do padrão serve ao arranjo dele, e não ao que o trecho escolheu.
 * Espelha `padrao_para_o_arranjo`, em `backend/app/domain/short/arranjo_short.py`.
 */
function herdaOTamanho(arranjo: string, doPadrao: string | undefined) {
  return !arranjo || arranjo === doPadrao || ![arranjo, doPadrao].includes(PESSOA_EM_JANELA);
}

/**
 * O palco como está na tela, para guardar num preset: o do trecho, e no que ele não decidiu, o
 * padrão do corte. Só com o do trecho, regravar o preset a partir de um que o SEGUE o esvaziava,
 * e todos os que seguem o preset perdiam o palco junto.
 */
export function fotoDoPalco(
  short: ShortSugerido,
  padrao: Partial<PalcoShortPreset> | undefined,
): PalcoShortPreset {
  const proprio = palcoDoShort(short);
  if (!padrao) return proprio;
  const herdado: Partial<PalcoShortPreset> = { ...padrao };
  if (!herdaOTamanho(proprio.arranjo, padrao.arranjo)) delete herdado.ajustes;
  const campos = Object.keys(proprio) as (keyof PalcoShortPreset)[];
  return {
    ...proprio,
    ...Object.fromEntries(
      campos
        .filter((campo) => vazio(proprio[campo]) && !vazio(herdado[campo]))
        .map((campo) => [campo, herdado[campo]]),
    ),
    // Região a região; o trecho com preset de recortes próprio não herda nenhuma.
    recortes: { ...(short.palco_preset ? {} : padrao.recortes), ...proprio.recortes },
  };
}

/** `pronta` só quando se sabe o que o trecho herda: antes disso a foto sairia vazia. */
export function useFotoDoPalco(corteId: string, short: ShortSugerido) {
  const corte = usePalcoPadrao(corteId);
  const presets = useLayoutPresets({ tipo: 'palco_short' });
  const padrao = presets.data?.find((preset) => preset.id === corte.data?.palco_padrao);
  return {
    pronta: Boolean(corte.data && presets.data),
    tirar: () => fotoDoPalco(short, padrao?.payload as Partial<PalcoShortPreset> | undefined),
  };
}
