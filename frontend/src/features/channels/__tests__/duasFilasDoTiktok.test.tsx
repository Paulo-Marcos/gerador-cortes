import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { DestinoEscalonado, Escalonamento } from '../api/escalonamento';

/**
 * O TikTok tem duas filas na mesma conta, a dos shorts e a dos horizontais
 * (RN-29). A tela de Canais edita, restaura e sugere o ritmo de cada uma, e o
 * que se guarda aqui é que o gesto num formulário chega ao destino DELE.
 */
interface PropsDoForm {
  destino: DestinoEscalonado;
  onSave: (parametros: DestinoEscalonado['parametros']) => void;
  onReset: () => void;
  onSugerir: () => Promise<string[]>;
}

const h = vi.hoisted(() => ({
  forms: [] as unknown[],
  salvar: vi.fn(),
  resetar: vi.fn(),
  sugerir: vi.fn(async () => ({ blocos: ['15:00'] })),
}));

vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('../BlocosDoDestinoForm', async (original) => {
  const real = await original<typeof import('../BlocosDoDestinoForm')>();
  return {
    ...real,
    BlocosDoDestinoForm: (props: Parameters<typeof real.BlocosDoDestinoForm>[0]) => {
      h.forms.push(props);
      return real.BlocosDoDestinoForm(props);
    },
  };
});
vi.mock('../api/escalonamento', () => ({ escalonamentoApi: { sugerirBlocos: h.sugerir } }));

const ritmo = (...blocos: string[]) => ({
  blocos,
  itens_por_bloco: 1,
  teto_por_dia: 3,
  intervalo_minimo_min: 180,
  dias_ativos: [0, 1, 2, 3, 4, 5, 6],
});
const destino = (id: string, rotulo: string, ...blocos: string[]): DestinoEscalonado => ({
  destino: id,
  rotulo,
  parametros: ritmo(...blocos),
  padrao: ritmo(...blocos),
  personalizado: true,
});
const DADOS: Escalonamento = {
  faixas: [],
  faixas_padrao: [],
  publico_personalizado: false,
  dias_da_semana: ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo'],
  destinos: [
    destino('tiktok', 'TikTok (shorts)', '16:00', '19:00'),
    destino('tiktok_horizontal', 'TikTok (horizontal)', '14:30', '17:30'),
  ],
};
vi.mock('../useEscalonamento', () => ({
  useEscalonamento: () => ({ data: DADOS, isLoading: false, isError: false }),
  useSalvarPublico: () => ({ isPending: false, mutate: vi.fn() }),
  useSalvarDestino: () => ({ isPending: false, mutate: h.salvar }),
  useResetarEscalonamento: () => ({ isPending: false, mutate: h.resetar }),
}));

const { EscalonamentoSection } = await import('../EscalonamentoSection');

describe('as duas filas do TikTok na tela de Canais', () => {
  let html = '';
  const form = (id: string) => (h.forms as PropsDoForm[]).find((f) => f.destino.destino === id)!;

  beforeEach(() => {
    h.forms.length = 0;
    vi.clearAllMocks();
    html = renderToStaticMarkup(<EscalonamentoSection />);
  });

  it('mostra um formulário por fila, com nome e horas próprios', () => {
    expect(html).toContain('Salvar TikTok (shorts)');
    expect(html).toContain('Salvar TikTok (horizontal)');
    expect(html).toContain('value="16:00"');
    expect(html).toContain('value="14:30"');
  });

  it('avisa que as duas vão para a mesma conta', () => {
    expect(html).toContain('duas filas na mesma conta');
    expect(html).toContain('Horas iguais nas duas');
  });

  it.each(['tiktok', 'tiktok_horizontal'])('salvar, restaurar e sugerir em %s só tocam nele', async (id) => {
    form(id).onSave(ritmo('11:00'));
    form(id).onReset();
    const sugeridos = await form(id).onSugerir();

    expect(h.salvar.mock.calls.map(([pedido]) => pedido)).toEqual([
      { destino: id, parametros: ritmo('11:00') },
    ]);
    expect(h.resetar.mock.calls.map(([chave]) => chave)).toEqual([id]);
    expect(h.sugerir.mock.calls).toEqual([[id]]);
    expect(sugeridos).toEqual(['15:00']);
  });
});
