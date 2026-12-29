import { useQueryClient } from '@tanstack/react-query';
import { PALCO_KEY } from './useShortsDoCorte';

/**
 * Regravar ou apagar um preset muda o palco de quem o segue, sem passar pelo trecho nem pelo
 * corte: sem reler os dois, a tela segue desenhando o preset antigo ou o que não existe mais.
 */
export function useRelerOPalco(): () => void {
  const qc = useQueryClient();
  return () => {
    for (const queryKey of [['shorts', 'corte'], ['shorts', 'palco-padrao'], PALCO_KEY]) {
      void qc.invalidateQueries({ queryKey });
    }
  };
}
