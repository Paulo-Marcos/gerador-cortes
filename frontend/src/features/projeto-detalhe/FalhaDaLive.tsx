import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { useReiniciarComAviso } from '@/features/projetos/useReiniciarLive';
import type { Projeto } from '@/types/models';

/**
 * A live parou com erro: o motivo que o backend guardou e o "Reiniciar", que retoma da etapa
 * que falhou (D-1308). É aonde o "Ver o que falhou" da Biblioteca leva.
 */
export function FalhaDaLive({ projeto }: { projeto: Pick<Projeto, 'id' | 'erro_msg'> & Partial<Pick<Projeto, 'video_montado'>> }) {
  const { reiniciando, reiniciar } = useReiniciarComAviso(projeto.id);
  return (
    <EstadoDeErro
      className="p-6"
      titulo={projeto.video_montado ? 'A montagem deste vídeo falhou' : 'O preparo desta live falhou'}
      motivo={projeto.erro_msg || 'O app não guardou o motivo.'}
      acao={reiniciando ? 'Reiniciando…' : projeto.video_montado ? 'Reiniciar a montagem' : 'Reiniciar a live'}
      aoTentar={reiniciando ? () => undefined : reiniciar}
    />
  );
}
