import { describe, expect, it } from 'vitest';
import type { PendenciaDePublicacao, PendenciasDaFila } from '../loteApi';
import { diasDesde, falaDaPendencia, loteSaiuDaFila, textoDaIdade, vivasForaDoCartao } from '../pendencias';
import type { LotePublicacao } from '../shortsApi';

// RN-54: as palavras da pendência e quem aparece onde. O prazo é do backend.

const pendencia = (extra: Partial<PendenciaDePublicacao>) =>
  ({ id: 'r1', lote_id: 'l1', estado: 'sua_vez', ...extra }) as PendenciaDePublicacao;
const lista = (vivas: PendenciaDePublicacao[], fora: PendenciaDePublicacao[] = []): PendenciasDaFila => ({
  prazo_dias: 14,
  vivas,
  fora,
});
const lote = (extra: Partial<LotePublicacao> = {}) => ({ lote_id: 'l1', terminou: true, ...extra }) as LotePublicacao;

describe('a idade', () => {
  it('conta dias completos a partir do UTC sem fuso que o backend manda', () => {
    const agora = Date.parse('2026-12-22T12:00:00Z');
    expect(diasDesde('2026-12-22T00:00:00', agora)).toBe(0);
    expect(diasDesde('2026-12-21T12:00:01', agora)).toBe(0);
    expect(diasDesde('2026-12-21T12:00:00', agora)).toBe(1);
    expect(diasDesde('2026-12-07T11:00:00.123456', agora)).toBe(15);
    expect(diasDesde('2026-12-25T00:00:00', agora)).toBe(0);
    expect(diasDesde('não é data', agora)).toBe(0);
  });

  it('fala em português', () => {
    expect([0, 1, 2, 32].map(textoDaIdade)).toEqual(['hoje', 'há 1 dia', 'há 2 dias', 'há 32 dias']);
  });
});

describe('o que a linha diz em cada estado', () => {
  it.each([
    ['sua_vez', 'sua vez', 'Publiquei', ''],
    ['conferir', 'conferir', 'Saiu no ar', ''],
    ['aguardando', 'não enviado', 'Publiquei', 'Publique de novo'],
    ['preparando', 'interrompido', 'Publiquei', 'Confira no perfil'],
  ] as const)('%s', (estado, selo, publiquei, recado) => {
    const fala = falaDaPendencia(pendencia({ estado }));
    expect(fala).toMatchObject({ selo, publiquei });
    expect(fala.recado).toContain(recado);
  });
});

describe('o cartão do lote e a lista não se repetem', () => {
  it('a viva que o cartão já mostra não entra na lista; sem cartão, entra', () => {
    const vivas = [pendencia({}), pendencia({ id: 'r2', lote_id: 'outro' })];
    expect(vivasForaDoCartao(lista(vivas), lote()).map((p) => p.id)).toEqual(['r2']);
    expect(vivasForaDoCartao(lista(vivas), null).map((p) => p.id)).toEqual(['r1', 'r2']);
    expect(vivasForaDoCartao(undefined, null)).toEqual([]);
  });

  it('o lote terminado sai do cartão quando um item dele sai da fila; em curso, nunca', () => {
    const vencida = lista([], [pendencia({ situacao: 'vencida' })]);
    expect(loteSaiuDaFila(lote(), vencida)).toBe(true);
    expect(loteSaiuDaFila(lote({ terminou: false }), vencida)).toBe(false);
    expect(loteSaiuDaFila(lote({ lote_id: 'outro' }), vencida)).toBe(false);
    expect(loteSaiuDaFila(lote(), lista([pendencia({})]))).toBe(false);
    expect(loteSaiuDaFila(lote(), undefined)).toBe(false);
  });
});
