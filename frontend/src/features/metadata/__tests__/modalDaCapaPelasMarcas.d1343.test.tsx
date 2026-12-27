import { afterEach, expect, it, vi } from 'vitest';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { EstiloDaCapaModal } from '../EstiloDaCapaModal';

// D-1343 (RN-79): o modal "Estilizar capa" entrega à prévia as marcas do corte aberto.

vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});
const recebidas = vi.hoisted(() => [] as unknown[]);
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PreviaDaCapa', () => ({
  PreviaDaCapa: ({ marcas }: { marcas?: unknown }) => {
    recebidas.push(marcas);
    return null;
  },
}));
vi.mock('../ControlesDaCapa', () => ({ ComponentesDaCapa: () => null, EscolhaDoEstilo: () => null }));
vi.mock('../PresetsDaCapa', () => ({ PresetsDaCapa: () => null }));

let tela: Tela | undefined;
afterEach(async () => {
  await tela?.limpar();
  tela = undefined;
  recebidas.length = 0;
});

const abrir = async (corteId?: string) => {
  const painel = { salvo: { estilo: null, fundo: null, visiveis: null, posicoes: null }, arte: '' };
  tela = await montarDialogo(
    <EstiloDaCapaModal open onClose={() => undefined} corteId={corteId} etiqueta="juro" />,
    clienteSemRede((qc) => {
      qc.setQueryData(['capa-tiktok-estilo', corteId ?? 'sem-corte'], painel);
      qc.setQueryData(corteKey('k1'), { id: 'k1', projeto_id: 'p1', is_fire: true, is_leitura: 1 });
    }),
  );
  return recebidas.at(-1);
};

it('com corte, a prévia recebe o Fire e a Leitura dele', async () => {
  expect(await abrir('k1')).toEqual({ fire: true, leitura: true });
});

it('sem corte (a tela de Canais), vai sem marcas', async () => {
  expect(await abrir()).toBeUndefined();
  expect(recebidas.length).toBeGreaterThan(0);
});
