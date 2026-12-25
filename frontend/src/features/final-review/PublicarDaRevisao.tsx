import { useMemo } from 'react';
import { cortesParaYoutube } from '@/features/projeto-detalhe/listasDePublicacao';
import { PublicarMassaModal } from '@/features/projeto-detalhe/PublicarMassaModal';
import type { StatusExportCorte } from '@/types/models';

type PublicarDaRevisaoProps = {
  open: boolean;
  onClose: () => void;
  projetoId: string;
  exportados: StatusExportCorte[] | undefined;
};

/**
 * O lote do YouTube aberto da Revisão: o mesmo modal de Cortes da live e de Metadados, com os
 * mesmos cortes que o botão conta. A lista é guardada porque a tela se redesenha a cada passo
 * do vídeo, e uma lista nova faria o modal pedir a agenda de novo.
 */
export function PublicarDaRevisao({ open, onClose, projetoId, exportados }: PublicarDaRevisaoProps) {
  const cortesProntos = useMemo(() => cortesParaYoutube(exportados ?? []), [exportados]);
  return <PublicarMassaModal open={open} onClose={onClose} projetoId={projetoId} cortesProntos={cortesProntos} />;
}
