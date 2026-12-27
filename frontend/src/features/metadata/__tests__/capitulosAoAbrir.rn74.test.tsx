import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar, montar } from '../../editor/__tests__/domMinimo';
import { renderToStaticMarkup } from 'react-dom/server';
import type { Corte } from '@/types/models';

// RN-74: abrir o corte conserta a lista torta uma vez; o que se digita depois não paga IA.

const h = vi.hoisted(() => ({
  meta: {} as Record<string, unknown>,
  consertar: vi.fn(),
  refazer: vi.fn(),
  regerar: vi.fn(),
  avisos: [] as string[],
}));

vi.mock('@/components/ui/toaster', () => ({
  useToast: () => ({ notify: (texto: string) => h.avisos.push(texto) }),
}));
vi.mock('@/features/ia', () => ({ geracaoIaApi: { regerarMetadadosClaude: h.regerar }, useUltimaGeracao: () => ({ data: null }) }));
vi.mock('../api/metadados', () => ({
  metadadosApi: {
    obterMetadado: async () => ({ ...h.meta }),
    atualizarMetadado: async (_id: string, patch: object) => {
      h.meta = { ...h.meta, ...patch };
      return {};
    },
    consertarCapitulos: h.consertar,
    refazerCapitulos: h.refazer,
  },
}));

const { useMetadataCard } = await import('../useMetadataCard');
const { AvisoDoDesfazer } = await import('../MetadataCard');
let card: ReturnType<typeof useMetadataCard>;
let limpar: () => Promise<void>;

function Sonda() {
  card = useMetadataCard({ projetoId: 'p1', cut: { id: 'c1' } as Corte, variant: 'modal' });
  return null;
}

async function abrir(meta: Record<string, unknown>) {
  h.meta = { titulo_youtube: 'T', descricao_youtube: '00:00 torta', ...meta };
  const cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
  await assentar();
}

beforeEach(() => {
  h.avisos = [];
  h.consertar.mockReset().mockImplementation(async () => {
    h.meta = { ...h.meta, descricao_youtube: '00:00 certa', capitulos_a_consertar: false };
    return { consertou: true };
  });
  h.refazer.mockReset().mockImplementation(async () => {
    h.meta = { ...h.meta, descricao_youtube: '00:00 nova' };
    return {};
  });
});
afterEach(() => limpar());

it('abrir o corte com a lista torta conserta uma vez e mostra a certa', async () => {
  await abrir({ capitulos_a_consertar: true });
  expect(h.consertar).toHaveBeenCalledExactlyOnceWith('c1');
  expect(card.description).toBe('00:00 certa');
  expect(h.avisos).toEqual(['Tempo dos capítulos acertado.']);
});

it('a lista boa não chama nada, nem a que o operador entorta com o corte aberto', async () => {
  await abrir({ capitulos_a_consertar: false });
  h.meta = { ...h.meta, capitulos_a_consertar: true };
  card.invalidate();
  await assentar();
  expect(card.meta?.capitulos_a_consertar).toBe(true);
  expect(h.consertar).not.toHaveBeenCalled();
});

it('a IA fora do ar não fica tentando de novo, e a tela diz', async () => {
  h.consertar.mockImplementation(async () => {
    throw new Error('IA fora do ar');
  });
  await abrir({ capitulos_a_consertar: true });
  card.invalidate();
  await assentar();
  expect(h.consertar).toHaveBeenCalledTimes(1);
  expect(h.avisos).toEqual(['IA fora do ar']);
  expect(card.capitulos.consertando).toBe(false);
});

it('refazer troca a lista, e o Desfazer devolve a de antes', async () => {
  await abrir({});
  card.capitulos.refazer();
  // O título digitado enquanto a IA pensa não é da conta dela.
  card.setTitle('digitado');
  await assentar();
  expect(card.description).toBe('00:00 nova');
  expect(card.title).toBe('digitado');
  expect(card.desfazerIa).toEqual({ descricao_youtube: '00:00 torta' });
  card.desfazerGeracao();
  await assentar();
  expect(card.description).toBe('00:00 torta');
});

it('a faixa do Desfazer diz o que mudou: só os capítulos', async () => {
  await abrir({});
  card.capitulos.refazer();
  await assentar();
  const faixa = renderToStaticMarkup(<AvisoDoDesfazer card={card} />);
  expect(faixa).toContain('A IA reescreveu os capítulos.');
  const regerado = { ...card, desfazerIa: { titulo_youtube: 'T', descricao_youtube: 'D' } };
  expect(renderToStaticMarkup(<AvisoDoDesfazer card={regerado} />)).toContain('título, texto da capa');
});

it('refazer com um Regerar por desfazer não perde o texto do operador', async () => {
  const dele = { titulo_youtube: 'Meu', texto_capa: 'MINHA', descricao_youtube: 'Dele', tags_youtube: ['minha'] };
  await abrir(dele);
  h.regerar.mockImplementation(async () => {
    h.meta = { ...h.meta, titulo_youtube: 'IA', texto_capa: 'IA', descricao_youtube: 'IA', tags_youtube: ['ia'] };
  });
  card.generateMetadataClaude.mutate('claude');
  await assentar();
  expect(card.desfazerIa).toMatchObject(dele);
  card.capitulos.refazer();
  await assentar();
  expect(card.description).toBe('00:00 nova');
  expect(card.desfazerIa).toMatchObject(dele);
});
