import type { PalcoShortPreset } from '@/types/presets';
import { decidido } from './aplicarPalco';

/**
 * O preset de palco não marca de onde sai a pessoa nem a tela. Ele só monta onde o próprio corte
 * tem região marcada; nos outros, o short sai sem palco e a prévia some.
 */
export const semJanela = (payload: Partial<PalcoShortPreset> | null | undefined): boolean =>
  !decidido(payload?.recortes);

const SEM_NADA =
  'Este palco não tem janela marcada: falta dizer onde estão a pessoa ou a tela no vídeo. ' +
  'Sem isso o short sai sem palco, só com o recorte 9:16. Guardar assim mesmo?';

const PERDE_AS_DELE =
  'O preset tem janelas marcadas, e o palco que está na tela não tem. ' +
  'Regravar apaga as janelas dele, em todos os cortes que o seguem. Regravar assim mesmo?';

/**
 * Avisa antes de guardar um palco sem janela; `false` = o operador desistiu.
 *
 * Calado quando o preset não perde nada e o palco monta com as janelas do corte, ou quando o plano
 * não veio e não se sabe se monta.
 */
export function confirmarSemJanela(
  foto: Partial<PalcoShortPreset>,
  { plano, anterior }: { plano: { recortes?: unknown[] } | null | undefined; anterior?: Partial<PalcoShortPreset> | null },
): boolean {
  if (!semJanela(foto)) return true;
  if (anterior && !semJanela(anterior)) return confirm(PERDE_AS_DELE);
  return plano?.recortes?.length !== 0 || confirm(SEM_NADA);
}
