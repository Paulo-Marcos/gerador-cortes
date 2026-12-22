import type { PedidoConfirmacao } from '@/components/ui/confirm-dialog';
import { recusadoSemCapa } from '@/features/shorts/semCapa';
import { mensagemErro } from '@/lib/mensagemErro';
import type { StatusExportCorte } from '@/types/models';

// RN-51: o corte longo sem capa no YouTube, na tela da live.

/** Só a capa separa este corte do YouTube: aí a linha oferece "Enviar sem capa". */
export function faltaSoACapa(status: StatusExportCorte): boolean {
  return (
    status.video_pronto && status.metadados_completos && !status.thumbnail_pronta && !status.youtube_url_publicado
  );
}

/**
 * O upload falhou. Recusado só pela capa, a tela diz por quê e pergunta; o resto é aviso.
 * Cobre a tela que ainda não sabia que a capa sumiu.
 */
export function tratarFalhaDoEnvio(
  erro: unknown,
  tela: {
    perguntar: (pedido: PedidoConfirmacao, acao: () => void) => void;
    avisar: (texto: string, opcoes: { tone: 'error' }) => void;
    enviarSemCapa: () => void;
  },
) {
  const motivo = mensagemErro(erro, 'Falha ao enviar para o YouTube.');
  if (!recusadoSemCapa(erro)) {
    tela.avisar(motivo, { tone: 'error' });
    return;
  }
  tela.perguntar(
    { titulo: 'Este corte está sem capa', descricao: motivo, confirmLabel: 'Publicar sem capa' },
    tela.enviarSemCapa,
  );
}
