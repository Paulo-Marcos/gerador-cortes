import { usePendenciasDaFila } from '@/upgrade/PendenciasNaFila';
import FilaPage from './FilaPage';

// RN-54 · a rota `/fila`: a consulta das pendências fica aqui, e a página só desenha.
// `null` no lote porque esta tela não tem o cartão dele: nada a descontar da lista.
// O lote que ainda está subindo o backend já deixa de fora.
export default function FilaComPendencias() {
  return <FilaPage pendencias={usePendenciasDaFila(null)} />;
}
