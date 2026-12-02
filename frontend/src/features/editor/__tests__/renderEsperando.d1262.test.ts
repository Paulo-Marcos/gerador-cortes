import { describe, expect, it } from 'vitest';
import type { PipelineStatusResponse } from '@/types/models';
import { desfechoDoRender } from '../useRender';

// D-1262: o `/pipeline-status` ganhou o estado `waiting` (o render disparado espera a vaga,
// a RAM ou o "Retomar" da fila pausada). Esperar não é acabar: o backend manda `running: true`,
// e a tela segue lendo o progresso em vez de dar o render por encerrado.

function emEspera(campos: Partial<PipelineStatusResponse> = {}): PipelineStatusResponse {
  return {
    fases: { raw: true, grade: false, overlays: false, compose: false, render_final: false, encode: false },
    overlays_count: 0,
    tem_etapas_concluidas: false,
    state: 'waiting',
    progress: 1,
    stage: 'Fila pausada: começa quando você retomar',
    running: true,
    elapsed_seconds: 12,
    error: '',
    ...campos,
  };
}

describe('desfechoDoRender com o render esperando a vez', () => {
  it('esperando a vez não acabou', () => {
    expect(desfechoDoRender(emEspera())).toEqual({ acabou: false, concluiu: false, falhou: false });
  });

  it('esperando sem vaga também não', () => {
    expect(desfechoDoRender(emEspera({ stage: 'Aguardando vez na fila de render' })).acabou).toBe(false);
  });
});
