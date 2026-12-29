import { QueryClient } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { rawEditorPath } from '@/features/post-production/postProductionNavigation';
import { buscarStatusBruto, statusBrutoKey } from '../../useBruto';
import type { AvaliacaoBruto } from '../api/avaliacaoBruto';
import { type EsperaDaNota, LIMITE_DA_ESPERA_MS, notaACaminho } from '../notaNovaACaminho';
import { pontoPedido } from '../pontoDoMotivo';
import { avaliacaoBrutoKey } from '../useAvaliacaoBruto';

const h = vi.hoisted(() => ({ status: 'pronto' }));
vi.mock('../../api/bruto', () => ({ brutoApi: { statusClipBruto: async () => ({ status: h.status }) } }));
vi.mock('@/features/shorts/legendasDoCorte', () => ({ atualizarLegendasDoCorte: async () => undefined }));

const nota = (do_bruto_atual: boolean) => ({ id: 'n', do_bruto_atual }) as AvaliacaoBruto;
const lida = (data: AvaliacaoBruto | null, dataUpdatedAt: number, errorUpdatedAt = 0) =>
  ({ data, dataUpdatedAt, errorUpdatedAt });

describe('D-1344 · a nota que ainda vem', () => {
  const espera: EsperaDaNota = { desde: 1_000 };

  it('sem bruto novo, não há o que esperar', () => {
    expect(notaACaminho(null, lida(nota(false), 2_000))).toBe(false);
    expect(notaACaminho(undefined, lida(null, 2_000))).toBe(false);
  });

  it('espera enquanto a nota lida é a do bruto anterior, e para quando chega outra', () => {
    expect(notaACaminho(espera, lida(nota(false), 2_000))).toBe(true);
    expect(notaACaminho(espera, lida(nota(true), 2_000))).toBe(false);
  });

  it('a nota lida antes de se saber do bruto não vale: era a dele na época', () => {
    expect(notaACaminho(espera, lida(nota(true), 999))).toBe(true);
  });

  it('o primeiro bruto do corte espera a primeira nota', () => {
    expect(notaACaminho(espera, lida(null, 2_000))).toBe(true);
  });

  it('desiste depois do limite: a avaliação pode ter falhado', () => {
    expect(notaACaminho(espera, lida(nota(false), 1_000 + LIMITE_DA_ESPERA_MS))).toBe(true);
    expect(notaACaminho(espera, lida(nota(false), 1_001 + LIMITE_DA_ESPERA_MS))).toBe(false);
  });

  it('desiste também quando a leitura só falha, em vez de girar para sempre', () => {
    expect(notaACaminho(espera, lida(nota(true), 999, 1_000 + LIMITE_DA_ESPERA_MS))).toBe(true);
    expect(notaACaminho(espera, lida(nota(true), 999, 1_001 + LIMITE_DA_ESPERA_MS))).toBe(false);
  });
});

describe('D-1344 · o fim da geração do bruto abre a espera', () => {
  const recado = (qc: QueryClient) => qc.getQueryData<EsperaDaNota>(['avaliacao-bruto-espera', 'c1']);
  let qc: QueryClient;
  beforeEach(() => {
    h.status = 'pronto';
    qc = new QueryClient();
    qc.setQueryData(avaliacaoBrutoKey('c1'), nota(true));
  });

  it('de processando para pronto: espera a nota dele', async () => {
    qc.setQueryData(statusBrutoKey('c1'), { status: 'processando' });
    await buscarStatusBruto(qc, 'c1');
    expect(recado(qc)?.desde).toBeGreaterThan(0);
  });

  it('bruto que já estava pronto, ou que falhou, não abre espera', async () => {
    qc.setQueryData(statusBrutoKey('c1'), { status: 'pronto' });
    await buscarStatusBruto(qc, 'c1');
    expect(recado(qc)).toBeUndefined();

    h.status = 'erro';
    qc.setQueryData(statusBrutoKey('c1'), { status: 'processando' });
    await buscarStatusBruto(qc, 'c1');
    expect(recado(qc)).toBeUndefined();
  });
});

describe('D-1344 · o ponto do motivo no endereço', () => {
  it('o endereço que a Pós monta é o que a tela de corte lê', () => {
    const [caminho, busca] = rawEditorPath('p1', 'c1', 7275.25).split('?');
    expect(caminho).toBe('/projetos/p1/cortes/c1');
    expect(pontoPedido(new URLSearchParams(busca))).toBe(7275.25);
  });

  it('sem ponto, ou com um ilegível, abre no início do corte', () => {
    expect(rawEditorPath('p1', 'c1')).toBe('/projetos/p1/cortes/c1?fase=1');
    expect(pontoPedido(new URLSearchParams('fase=1'))).toBeUndefined();
    expect(pontoPedido(new URLSearchParams('ponto=abc'))).toBeUndefined();
    expect(pontoPedido(new URLSearchParams('ponto='))).toBeUndefined();
  });
});
