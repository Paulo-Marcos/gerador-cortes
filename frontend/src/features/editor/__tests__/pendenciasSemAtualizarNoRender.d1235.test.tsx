import { flushSync } from 'react-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar } from './domMinimo';
import { abrirComOTrilho, atualizacoesNoRender, barra, comecarUmaBusca } from './pendenciasComOTrilho';

// D-1235 · No Editor, em dev, o console acusava "Cannot update a component
// (AvisoDeSincroniaDoApp) while rendering a different component (PendenciasDoCorte)".
// O porquê está em `pendenciasComOTrilho.tsx`. Este caso: trocar de corte.

const h = vi.hoisted(() => ({ corte: vi.fn(), conferir: vi.fn(), bruto: vi.fn() }));
vi.mock('../api/cortes', () => ({ cortesApi: { obterCorte: h.corte } }));
vi.mock('../api/cenas', () => ({ cenasApi: { conferirOrigem: h.conferir } }));
vi.mock('../api/bruto', () => ({ brutoApi: { statusClipBruto: h.bruto } }));

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  vi.restoreAllMocks();
});

describe('D-1235 · as pendências não atualizam o aviso de sincronia durante o render', () => {
  it('trocar de corte enquanto uma busca começa não faz o React acusar', async () => {
    const aberto = await abrirComOTrilho(h);
    limpar = aberto.limpar;
    const erro = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    flushSync(() => {
      comecarUmaBusca(aberto.qc);
      barra.trocar('c2');
    });
    await assentar();
    expect(h.corte).toHaveBeenCalledWith('c2'); // as pendências do corte novo rodaram de fato
    expect(atualizacoesNoRender(erro)).toEqual([]);
  });
});
