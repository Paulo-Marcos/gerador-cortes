import { describe, expect, it } from 'vitest';
import { VIDEOS_BASE } from '@/lib/api';
import { mesclarFila, parseStoredQueue, serializeQueue } from '../useWorkbenchQueue';

// D-1146: a capa do corte fica no job da fila e a fila inteira vai para o localStorage a cada
// poll. Recarregar a página lê de volta pelo `parseStoredQueue`: sem a capa ali, o job
// terminal (que o backend já não publica) voltaria sem capa para sempre.

const REMOTO = {
  id: 'render:c7',
  tipo: 'render',
  familia: 'midia' as const,
  rotulo_tipo: 'render',
  corte_id: 'c7',
  projeto_id: 'p1',
  corte_numero: 7,
  projeto_titulo: 'LIVE 265',
  estado: 'concluido' as const,
  progresso: 100,
  etapa: 'Render pronto',
  erro: '',
  thumbnail_path: 'cortes/c7/thumb.jpg',
};

describe('a capa no localStorage', () => {
  it('sobrevive à ida e volta (recarregar a página)', () => {
    const fila = mesclarFila({ jobs: [], dispensados: [] }, [REMOTO], 1);
    const lida = parseStoredQueue(serializeQueue(fila));
    expect(lida?.jobs[0].capa).toBe(`${VIDEOS_BASE}/p1/cortes/c7/thumb.jpg`);
  });

  it('fila salva antes da D-1146, sem capa, volta com capa nula', () => {
    const antiga = JSON.stringify({ jobs: [{ id: 'render:c7', estado: 'concluido' }], dispensados: [] });
    expect(parseStoredQueue(antiga)?.jobs[0].capa).toBeNull();
  });
});
