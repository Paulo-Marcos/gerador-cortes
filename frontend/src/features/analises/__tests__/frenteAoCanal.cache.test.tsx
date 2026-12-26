import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import type { FrenteAoCanal, TipoDeVideo } from '../api';

// RN-68: a lista guardada não pode contradizer a última sincronização nem o tipo escolhido.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  return { status: vi.fn(), sincronizar: vi.fn(), lista: vi.fn() };
});
vi.mock('../api', () => ({
  analisesApi: { obterYoutubeStatsStatus: h.status, sincronizarYoutubeStats: h.sincronizar, frenteAoCanal: h.lista },
}));

import { falarDaBase, falarDoAndamento, falarDoPalpite } from '../frenteAoCanal';
import { statusDoYoutube, useSincronizarYoutube } from '../useAnalises';
import { useFrenteAoCanal } from '../useFrenteAoCanal';

const CHAVE = ['analises', 'frente-ao-canal', 'corte', 0];
const lista = (total: number) => ({ total }) as FrenteAoCanal;

let qc: QueryClient;
beforeEach(() => {
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.clearAllMocks();
});
const montar = (no: React.ReactNode) =>
  montarComElementos(
    <MemoryRouter>
      <QueryClientProvider client={qc}>{no}</QueryClientProvider>
    </MemoryRouter>,
  );

describe('a lista se refaz com a sincronização', () => {
  it('quando a pendência do YouTube se resolve', async () => {
    qc.setQueryData(CHAVE, lista(0));
    const perguntar = () => qc.fetchQuery({ ...statusDoYoutube(qc), staleTime: 0 });
    h.status.mockResolvedValue({ total: 0, falha: { precisa_reautorizar: true } });
    await perguntar();
    expect(qc.getQueryState(CHAVE)?.isInvalidated).toBe(false);
    h.status.mockResolvedValue({ total: 300, falha: null });
    await perguntar();
    expect(qc.getQueryState(CHAVE)?.isInvalidated).toBe(true);
  });

  it.each([
    ['ok', true],
    ['erro', false],
  ])('quando o botão sincroniza (resposta %s: refaz=%s)', async (status, refaz) => {
    qc.setQueryData(CHAVE, lista(0));
    h.sincronizar.mockResolvedValue({ status });
    let sincronizar: ReturnType<typeof useSincronizarYoutube> | undefined;
    const Sonda = () => {
      sincronizar = useSincronizarYoutube();
      return null;
    };
    const tela = montar(<Sonda />);
    await assentar();
    await sincronizar?.mutateAsync();
    expect(qc.getQueryState(CHAVE)?.isInvalidated).toBe(refaz);
    await tela.limpar();
  });
});

describe('a lista mostrada enquanto a outra carrega', () => {
  const ver = async (tipo: TipoDeVideo, pagina: number) => {
    let visto: FrenteAoCanal | undefined;
    const Sonda = () => {
      const [alvo, setAlvo] = useState<{ tipo: TipoDeVideo; pagina: number }>({ tipo: 'corte', pagina: 0 });
      ir = () => setAlvo({ tipo, pagina });
      visto = useFrenteAoCanal(alvo.tipo, alvo.pagina).data;
      return <button type="button" onClick={ir}>ir</button>;
    };
    let ir: () => void = () => undefined;
    qc.setQueryData(CHAVE, lista(7));
    h.lista.mockReturnValue(new Promise(() => undefined));
    const tela = montar(<Sonda />);
    await assentar();
    expect(visto?.total).toBe(7);
    await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON')[0], 'onClick');
    await assentar();
    const agora = visto?.total;
    await tela.limpar();
    return agora;
  };

  it('na troca de página, a anterior segue à vista', async () => {
    expect(await ver('corte', 1)).toBe(7);
  });

  it('na troca de tipo, nunca os cortes sob o nome de shorts', async () => {
    expect(await ver('short', 0)).toBeUndefined();
  });
});

describe('as frases no singular e na retenção', () => {
  const dados = (extra: Partial<FrenteAoCanal>) => ({ medidos: 1, na_fila: 0, tipo_pela_duracao: 0, ...extra }) as FrenteAoCanal;
  const semBase = { valor: 40, mediana: null, diferenca: null, base: 13, base_desde: null, faltam: 7 };

  it('um vídeo só', () => {
    expect(falarDoAndamento(dados({}))).toBe('1 vídeo medido.');
    expect(falarDoPalpite(dados({}))).toBeNull();
    expect(falarDoPalpite(dados({ tipo_pela_duracao: 1 }))).toMatch(/^1 não saiu por este app: o tipo dele foi/);
    expect(falarDoPalpite(dados({ tipo_pela_duracao: 2 }))).toMatch(/^2 não saíram por este app: o tipo deles foi/);
  });

  it('na retenção dos cortes, os que faltam são os de duração parecida', () => {
    expect(falarDaBase(semBase, String, 'de duração parecida')).toBe(
      'Ainda sem base: faltam 7 vídeos medidos de duração parecida, de antes dele.',
    );
  });
});
