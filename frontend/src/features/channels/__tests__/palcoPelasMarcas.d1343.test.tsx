import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cortesApi } from '@/features/editor/api/cortes';
import { corteKey } from '@/features/editor/useCortes';
import { montar } from '@/features/editor/__tests__/domMinimo';
import { palcoApi } from '../api/canais';
import { PalcoDoCortePelaRota } from '../palcoDoEscopo';
import { usePalcoDoModal } from '../usePalcoDoModal';
import { usePalcoParaPrevia } from '../useChannels';

// D-1343: ligar o Fire ou a Leitura no corte troca a cor da prévia na hora, na
// página e no modal que edita o palco em rascunho.

const posicao = { automatica: true, x: 0, y: 0 };
const PALCO = {
  canal_id: 'c', estilo: 'limpo', estilos: ['atual', 'limpo'], fundo: 'aurora', fundos: ['aurora'],
  cabecalho: {
    ativo: true, nome: '', handle: '', imagem: '', nome_efetivo: 'Canal', handle_efetivo: '@canal', imagem_url: '',
    escala: 1, posicao, posicao_short: posicao, mostrar_imagem: true, mostrar_nome: true, mostrar_handle: true,
  },
  placa: { ativo: true, escala: 1, posicao },
  contorno_short: 32, fundo_short: 'palco', fundos_do_short: ['palco'], estilo_da_legenda: 'contorno', estilos_da_legenda: ['contorno'],
  cards: { ocultos: [], escala: 1, posicao }, tipos_de_cena: [],
};

let qc: QueryClient;

beforeEach(() => {
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(['canais'], { canais: [{ id: 'c', ativo: true }] });
  vi.spyOn(cortesApi, 'obterCorte').mockResolvedValue({ id: 'k1', projeto_id: 'p1', is_fire: true, is_leitura: 1 } as never);
  vi.spyOn(palcoApi, 'obter').mockResolvedValue(PALCO as never);
  vi.spyOn(palcoApi, 'doEscopo').mockResolvedValue({ tipo: 'short', origem: 'canal', efetivo: PALCO, projeto: {}, corte: {} } as never);
});

let tela: ReturnType<typeof montar>;
afterEach(() => tela.limpar());

/** Um hook lido dentro da rota do corte `k1`, como nas telas de shorts. */
function naRota<T>(usar: () => T): { atual: () => T } {
  let valor: T;
  function Sonda() {
    valor = usar();
    return null;
  }
  tela = montar(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/shorts/k1']}>
        <Routes>
          <Route path="/shorts/:corteId" element={<PalcoDoCortePelaRota tipo="short"><Sonda /></PalcoDoCortePelaRota>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { atual: () => valor };
}

describe('a prévia segue as marcas do corte (D-1343)', () => {
  it('a página desenha com as marcas do corte em foco, e troca quando ele muda', async () => {
    const palco = naRota(() => usePalcoParaPrevia());
    await vi.waitFor(() => expect(palco.atual().marcas).toEqual({ fire: true, leitura: true }));
    qc.setQueryData(corteKey('k1'), { id: 'k1', projeto_id: 'p1', is_fire: false, is_leitura: 0 });
    await vi.waitFor(() => expect(palco.atual().marcas).toEqual({ fire: false, leitura: false }));
  });

  it('o rascunho do modal também sai na cor do corte', async () => {
    const modal = naRota(() =>
      usePalcoDoModal({ tipo: 'short', projetoId: 'p1', corteId: 'k1', alvo: 'corte', aberto: true }),
    );
    await vi.waitFor(() => expect(modal.atual().componentes?.marcas).toEqual({ fire: true, leitura: true }));
  });
});
