import { flushSync } from 'react-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { corteKey } from '../useCortes';
import { assentar } from './domMinimo';
import { abrirComOTrilho, atualizacoesNoRender, barra, comecarUmaBusca, corteDe } from './pendenciasComOTrilho';

// D-1235 · O caso apontado no pedido: o corte ganha versão nova, e a conferência
// (que leva a versão na chave) cria a consulta nova no render das pendências.
// O porquê está em `pendenciasComOTrilho.tsx`.

const h = vi.hoisted(() => ({ corte: vi.fn(), conferir: vi.fn(), bruto: vi.fn() }));
vi.mock('../api/cortes', () => ({ cortesApi: { obterCorte: h.corte } }));
vi.mock('../api/cenas', () => ({ cenasApi: { conferirOrigem: h.conferir } }));
vi.mock('../api/bruto', () => ({ brutoApi: { statusClipBruto: h.bruto } }));

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  vi.restoreAllMocks();
});

describe('D-1235 · a versão nova do corte não atualiza o aviso de sincronia durante o render', () => {
  it('o corte muda enquanto uma busca começa, e o React não acusa', async () => {
    const aberto = await abrirComOTrilho(h);
    limpar = aberto.limpar;
    const conferenciasAntes = h.conferir.mock.calls.length;
    const erro = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    flushSync(() => {
      aberto.qc.setQueryData(corteKey('c1'), corteDe('c1'), { updatedAt: Date.now() + 1_000 });
      comecarUmaBusca(aberto.qc);
      barra.redesenhar();
    });
    await assentar();
    expect(h.conferir.mock.calls.length).toBeGreaterThan(conferenciasAntes); // a conferência seguiu a versão
    expect(atualizacoesNoRender(erro)).toEqual([]);
  });
});
