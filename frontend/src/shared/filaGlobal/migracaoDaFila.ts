import type { EstadoFila, QueueJob } from './useWorkbenchQueue';

// D-1146: saiu de `useWorkbenchQueue.tsx` para o arquivo caber no teto da catraca de tamanho
// (D-771) com a capa no job. É a leitura da fila v1, guardada no localStorage antes do D-425.

/** Migração da fila v1 (só render, sem estado): vira job de render rodando. */
export function migrarFilaV1(raw: string | null, agora: number = Date.now()): EstadoFila | null {
  if (!raw) return null;
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!Array.isArray(data)) return null;
  const jobs: QueueJob[] = [];
  for (const item of data) {
    if (typeof item !== 'object' || item === null) continue;
    const { corteId, projetoId, rotulo } = item as Record<string, unknown>;
    if (typeof corteId !== 'string' || corteId.length === 0) continue;
    const texto = typeof rotulo === 'string' ? rotulo : corteId;
    jobs.push({
      id: `render:${corteId}`,
      tipo: 'render',
      familia: 'midia',
      corteId,
      projetoId: typeof projetoId === 'string' ? projetoId : '',
      alvo: texto,
      rotuloTipo: 'render',
      rotulo: texto,
      estado: 'rodando',
      progresso: 0,
      etapa: 'Render final',
      erro: '',
      terminalDesde: null,
      iniciadoEm: agora,
      atualizadoEm: agora,
      historico: [],
      ausenteDesde: null,
    });
  }
  return { jobs, dispensados: [] };
}
