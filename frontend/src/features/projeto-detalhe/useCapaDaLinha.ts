import { comVersao, resolveThumbUrl } from '@/lib/api';
import { useHoraDaLeitura } from '@/hooks/useHoraDaLeitura';
import { exportStatusKey } from '@/shared/chavesDeCache';

/** D-969: a capa é regravada no mesmo arquivo e o navegador guarda a imagem pela
 *  URL. A hora da leitura do status de export (a que a tela já busca) é a versão
 *  que fura esse cache. */
export function useCapaDaLinha(projetoId: string, thumbnailPath?: string | null): string | null {
  const lidoEm = useHoraDaLeitura(exportStatusKey(projetoId));
  return comVersao(resolveThumbUrl(projetoId, thumbnailPath), lidoEm);
}
