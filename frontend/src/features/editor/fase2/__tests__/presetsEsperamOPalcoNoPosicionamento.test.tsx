import { QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { campo, clienteSemRede, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { ToastProvider } from '@/components/ui/toaster';
import type { AlvoDoEstilo } from '@/features/channels/palcoDoEscopo';
import { DEFAULT_YOUTUBE_LAYOUT } from '@/shared/palco/youtubeLayout';
import { PosicionamentoModal } from '../PosicionamentoModal';

// Aberto o modal de posição, o palco (nome, @, cards) vem do servidor. Antes de ele chegar, salvar um
// preset o gravava sem essa parte, e aplicar um perdia a do preset. O resto do modal não depende dele.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const PALCO = {
    canal_id: 'k1', estilo: 'atual', contorno_short: 9, fundo: 'grade', fundo_short: 'palco', estilo_da_legenda: 'contorno',
    cabecalho: { nome: 'Canal', handle: '@canal' }, placa: {}, cards: { ocultos: ['conceito'] },
  };
  const respostas: Record<string, unknown> = {
    '/api/channels': { canais: [{ id: 'k1', ativo: true }] },
    '/api/channels/k1/palco': PALCO,
    '/api/channels/k1/palco/do-escopo': { origem: 'canal', efetivo: PALCO },
  };
  const estado = {
    presas: [] as string[],
    falham: [] as string[],
    soltar: [] as (() => void)[],
    gravados: [] as { palco?: { cards?: { ocultos: string[] } } }[],
  };
  const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status });
  globalThis.fetch = (async (pedido: Request) => {
    const caminho = new URL(pedido.url).pathname;
    if (pedido.method === 'POST' && caminho.endsWith('/presets/layout')) {
      const corpo = JSON.parse(await pedido.text());
      estado.gravados.push(corpo.payload);
      return json({ id: 'novo', ...corpo });
    }
    if (estado.falham.includes(caminho)) return json({ detail: 'banco ocupado' }, 500);
    if (!respostas[caminho]) return new Promise<Response>(() => {});
    if (estado.presas.includes(caminho)) {
      return new Promise<Response>((r) => estado.soltar.push(() => r(json(respostas[caminho]))));
    }
    return json(respostas[caminho]);
  }) as typeof fetch;
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock('../CropPicker', () => ({ CropPicker: () => null }));
vi.mock('../SlotPreview', () => ({ SlotPreview: () => null }));
vi.mock('../PreviaQueCabe', () => ({ PreviaQueCabe: () => null }));
vi.mock('../MenuDoModal', () => ({ MenuDoModal: () => null, gruposDoModal: () => ['telas'] }));
vi.mock('../PaineisDoPalco', () => ({ PainelDoPalco: () => null, AbaixoDaPrevia: () => null }));
vi.mock('../PainelDasTelas', () => ({ PainelDasTelas: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: ({ acoes }: { acoes: React.ReactNode }) => <>{acoes}</> }));

const DO_ESCOPO = '/api/channels/k1/palco/do-escopo';
const DO_CANAL = '/api/channels/k1/palco';
const AVISO = 'Não consegui ler o palco';
const PRESET = { id: 'p1', nome: 'Meu', tipo: 'posicionamento', payload: { compartilhada: DEFAULT_YOUTUBE_LAYOUT.compartilhada } };

let tela: Tela;
const passar = async () => {
  await new Promise((r) => setTimeout(r, 20));
  await assentar();
};
const abrir = async (alvo: AlvoDoEstilo) => {
  tela = montarComElementos(
    <QueryClientProvider client={clienteSemRede((qc) => qc.setQueryData(['layout-presets', 'posicionamento'], [PRESET]))}>
      <ToastProvider>
        <PosicionamentoModal
          open onClose={() => undefined} mode="compartilhada" initialConfig={DEFAULT_YOUTUBE_LAYOUT.compartilhada}
          onSave={() => undefined} scopeLabel="Corte" videoSrc="" currentTime={0} fundo={DEFAULT_YOUTUBE_LAYOUT.fundo}
          placa={DEFAULT_YOUTUBE_LAYOUT.placa} projetoId="live1" corteId="c1" alvoDoEstilo={alvo}
        />
      </ToastProvider>
    </QueryClientProvider>,
  );
  Object.assign(globalThis.document, { body: { style: {} } });
  await passar();
};
/** Aplicar (a lista) e salvar como novo. */
const travados = () => [campo(tela, 'preset'), tela.botao('Salvar como novo')].map((n) => Boolean(n.props.disabled));

beforeEach(() => Object.assign(h, { presas: [], falham: [], soltar: [], gravados: [] }));
afterEach(() => tela.limpar());

it.each<[AlvoDoEstilo, string]>([
  ['corte', DO_ESCOPO],
  ['projeto', DO_ESCOPO],
  ['global', DO_CANAL],
  ['canal', DO_CANAL],
])('no alvo %s, os presets esperam a primeira leitura, e o preset salvo leva o palco', async (alvo, leitura) => {
  h.presas = [leitura];
  await abrir(alvo);
  expect(travados()).toEqual([true, true]);
  expect(campo(tela, 'preset').props.title).toContain('Espere o palco');
  expect(tela.botao('Salvar como novo').props.title).toContain('Espere o palco');
  expect(tela.texto()).not.toContain(AVISO);
  expect(Boolean(tela.botao('Aplicar e fechar').props.disabled)).toBe(false);

  h.soltar.forEach((soltar) => soltar());
  await passar();
  expect(travados()).toEqual([false, false]);
  expect(tela.botao('Salvar como novo').props.title).toBeUndefined();
  await tela.disparar(tela.botao('Salvar como novo'), 'onClick');
  await tela.digitar(campo(tela, 'nome'), 'Novo');
  await tela.disparar(tela.botao('Salvar'), 'onClick');
  await passar();
  expect(h.gravados.map((payload) => payload.palco?.cards?.ocultos)).toEqual([['conceito']]);
});

it.each<[string, AlvoDoEstilo, string]>([
  ['do palco do corte', 'corte', DO_ESCOPO],
  ['do palco do canal', 'global', DO_CANAL],
  ['dos canais', 'corte', '/api/channels'],
])('a falha na leitura %s avisa, e tentar de novo solta os presets', async (_, alvo, leitura) => {
  h.falham = [leitura];
  await abrir(alvo);
  expect(tela.texto()).toContain(AVISO);
  expect(travados()).toEqual([true, true]);
  expect(tela.botao('Salvar como novo').props.title).toContain('não foi lido');

  h.falham = [];
  await tela.disparar(tela.botao('Tentar de novo'), 'onClick');
  await passar();
  expect(tela.texto()).not.toContain(AVISO);
  expect(travados()).toEqual([false, false]);
});
