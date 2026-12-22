import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { PendenciaDePublicacao } from '@/features/shorts/loteApi';
import type { LotePublicacao } from '@/features/shorts/shortsApi';

// RN-54 na gaveta: a idade, dispensar, retomar e "só pendência viva", do clique ao pedido
// HTTP. O backend daqui é de mentira, mas guarda estado: o que a tela mostra depois do
// clique vem da resposta dele.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = {
    lote: null as unknown,
    vivas: [] as { id: string; situacao: string; retomada: boolean }[],
    fora: [] as { id: string; situacao: string; retomada: boolean }[],
    pedidos: [] as string[],
    quebrado: '',
    falhaDaFila: null as string | null,
  };
  const mover = (id: string, de: 'vivas' | 'fora', para: 'vivas' | 'fora', muda: object) => {
    const item = estado[de].find((p) => p.id === id);
    if (!item) return;
    estado[de] = estado[de].filter((p) => p.id !== id);
    estado[para] = [...estado[para], { ...item, ...muda }];
  };
  globalThis.fetch = (async (pedido: Request) => {
    const rota = new URL(pedido.url).pathname.replace('/api/shorts/lote', '');
    const corpo = pedido.method === 'POST' ? await pedido.text() : '';
    if (pedido.method === 'POST') estado.pedidos.push(`${rota} ${corpo}`.trim());
    if (estado.quebrado && rota.includes(estado.quebrado)) {
      return new Response('{"detail":"Este envio está em andamento."}', { status: 400 });
    }
    const [, , id, gesto] = rota.split('/');
    if (gesto === 'dispensar') mover(id, 'vivas', 'fora', { situacao: 'dispensada' });
    if (gesto === 'retomar') mover(id, 'fora', 'vivas', { situacao: 'viva', retomada: true });
    if (rota === '/confirmar') {
      estado.vivas = [];
      return new Response('{"confirmado":true}');
    }
    if (rota === '') return new Response(JSON.stringify({ lote: estado.lote }));
    if (rota.startsWith('/pendencias')) {
      return new Response(JSON.stringify({ prazo_dias: 14, vivas: estado.vivas, fora: estado.fora }));
    }
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/shared/filaGlobal/usePausaDaFila', () => ({
  usePausaDaFila: () => ({ pausada: false, mudando: false, alternar: () => undefined }),
}));
vi.mock('@/shared/filaGlobal/useWorkbenchQueue', async (original) => ({
  ...(await original<typeof import('@/shared/filaGlobal/useWorkbenchQueue')>()),
  useWorkbenchQueue: () => ({ jobs: [], grupos: [], falha: h.falhaDaFila, tentarDeNovo: () => undefined }),
}));

import { GavetaDaFila } from '../GavetaDaFila';

const pendencia = (id: string, extra: Partial<PendenciaDePublicacao> = {}): PendenciaDePublicacao => ({
  id,
  lote_id: 'antigo',
  alvo_tipo: 'short',
  alvo_id: `alvo-${id}`,
  plataforma: 'tiktok',
  plataforma_rotulo: 'TikTok',
  rotulo: `Vídeo ${id}`,
  estado: 'sua_vez',
  detalhe: 'a aba está pronta',
  agendado_para: '',
  idade_dias: 3,
  retomada: false,
  situacao: 'viva',
  ...extra,
});

const loteTerminado = (criadoEm: string): LotePublicacao =>
  ({
    lote_id: 'atual',
    criado_em: criadoEm,
    terminou: true,
    cancelado: false,
    raias: [
      {
        plataforma: 'tiktok',
        rotulo: 'TikTok',
        exige_humano: true,
        aviso: '',
        itens: [{ alvo_id: 'alvo-a', plataforma: 'tiktok', rotulo: 'Vídeo a', estado: 'sua_vez', detalhe: '', url: '', agendado_para: '' }],
      },
    ],
  }) as unknown as LotePublicacao;

let tela: Tela;
beforeEach(() => {
  Object.assign(h, { lote: null, vivas: [], fora: [], pedidos: [], quebrado: '', falhaDaFila: null });
});
afterEach(async () => {
  await tela.limpar();
  vi.useRealTimers();
});

const abrir = async () => {
  tela = await montarDialogo(
    <GavetaDaFila aberta aoFechar={() => undefined} aoAbrirTelaCheia={() => undefined} />,
    clienteSemRede(() => undefined),
  );
  await assentar();
};
const clicar = async (nome: string) => {
  const [botao] = tela.achar((n) => n.nodeName === 'BUTTON' && (n.props['aria-label'] ?? n.textContent.trim()) === nome);
  if (!botao) throw new Error(`não achei "${nome}"; a tela diz: ${tela.texto()}`);
  await tela.disparar(botao, 'onClick');
  await assentar();
};

describe('a pendência na gaveta', () => {
  it('mostra o vídeo, a rede e a idade, e a gaveta não diz que está vazia', async () => {
    h.vivas = [pendencia('a', { idade_dias: 9 }), pendencia('b', { idade_dias: 1, agendado_para: '25/12/2026 as 18:00' })];
    await abrir();

    expect(tela.texto()).toContain('Vídeo a');
    expect(tela.texto()).toContain('TikTok · há 9 dias');
    expect(tela.texto()).toContain('TikTok · há 1 dia · agendado para 25/12/2026 as 18:00');
    expect(tela.texto()).toContain('2 para publicar');
    expect(tela.texto()).not.toContain('Nada rodando agora');
    expect(tela.texto()).not.toContain('nada na fila');
  });

  it('a vencida fica recolhida, contada, e aparece com a explicação ao abrir', async () => {
    h.fora = [pendencia('velha', { situacao: 'vencida', idade_dias: 32 })];
    await abrir();
    expect(tela.texto()).toContain('Fora da fila1');
    expect(tela.texto()).not.toContain('Vídeo velha');
    expect(tela.texto()).not.toContain('para publicar');

    await clicar('Fora da fila1');
    expect(tela.texto()).toContain('Vídeo velhavencida');
    expect(tela.texto()).toContain('há 32 dias');
    expect(tela.texto()).toContain('Passaram de 14 dias ou foram dispensadas. Nada foi apagado');
  });

  it('dispensar: pede ao backend, tira da lista e guarda em "Fora da fila"', async () => {
    h.vivas = [pendencia('a'), pendencia('b')];
    await abrir();
    await clicar('Dispensar: Vídeo a (TikTok)');

    expect(h.pedidos).toEqual(['/pendencias/a/dispensar']);
    expect(tela.texto()).not.toContain('Vídeo a');
    expect(tela.texto()).toContain('Vídeo b');
    expect(tela.texto()).toContain('Fora da fila1');
  });

  it('retomar: pede ao backend e devolve à fila, com a idade de antes e a marca', async () => {
    h.fora = [pendencia('velha', { situacao: 'vencida', idade_dias: 32 })];
    await abrir();
    await clicar('Fora da fila1');
    await clicar('Retomar: Vídeo velha (TikTok)');

    expect(h.pedidos).toEqual(['/pendencias/velha/retomar']);
    expect(tela.texto()).toContain('Para publicar1');
    expect(tela.texto()).toContain('há 32 dias · retomada');
    expect(tela.texto()).not.toContain('Fora da fila');
  });

  it('"Publiquei" marca aquele vídeo naquela rede, e a lista se relê', async () => {
    h.vivas = [pendencia('a')];
    await abrir();
    await clicar('Publiquei: Vídeo a (TikTok)');

    expect(h.pedidos).toHaveLength(1);
    expect(h.pedidos[0]).toContain('/confirmar');
    expect(h.pedidos[0]).toContain('"alvo_id":"alvo-a","plataforma":"tiktok"');
    expect(tela.texto()).not.toContain('Vídeo a');
    expect(tela.texto()).toContain('Nada rodando agora');
  });

  it('o gesto recusado diz por quê, e a pendência continua lá', async () => {
    h.vivas = [pendencia('a')];
    h.quebrado = 'dispensar';
    await abrir();
    await clicar('Dispensar: Vídeo a (TikTok)');

    expect(tela.texto()).toContain('Este envio está em andamento.');
    expect(tela.texto()).toContain('Vídeo a');
  });

  it('o envio interrompido diz o que fazer, em vez do recado antigo do robô', async () => {
    h.vivas = [pendencia('a', { estado: 'preparando', detalhe: 'enviando o vídeo' })];
    await abrir();
    expect(tela.texto()).toContain('Confira no perfil antes de publicar de novo.');
    expect(tela.texto()).not.toContain('enviando o vídeo');
  });
});

describe('a consulta falhou', () => {
  it('avisa, em vez de dizer que não há nada', async () => {
    h.quebrado = 'pendencias';
    await abrir();
    expect(tela.texto()).toContain('Não consegui consultar as publicações pendentes');
    expect(tela.texto()).not.toContain('Nada rodando agora');
  });

  it('com a fila inteira sem resposta, um aviso só', async () => {
    h.quebrado = 'pendencias';
    h.falhaDaFila = 'sem backend';
    await abrir();
    expect(tela.texto()).toContain('Não consegui consultar a fila');
    expect(tela.texto()).not.toContain('publicações pendentes');
  });
});

describe('ao lado do lote que está na memória', () => {
  it('o cartão do lote mostra a idade, e o item dele não se repete na lista', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: Date.parse('2026-12-22T12:00:00Z') });
    h.lote = loteTerminado('2026-12-19T12:00:00');
    h.vivas = [pendencia('a', { lote_id: 'atual' }), pendencia('b')];
    await abrir();

    expect(tela.texto()).toContain('Publicação em lote');
    expect(tela.texto()).toContain('0/1 publicado · 1 com você · há 3 dias');
    expect(tela.texto()).toContain('Para publicar1');
    expect(tela.texto().split('Vídeo a')).toHaveLength(2);
  });

  it('o lote que venceu com o backend no ar sai do cartão e vai para "Fora da fila"', async () => {
    h.lote = loteTerminado('2026-11-19T12:00:00');
    h.fora = [pendencia('a', { lote_id: 'atual', situacao: 'vencida', idade_dias: 33 })];
    await abrir();

    expect(tela.texto()).not.toContain('Publicação em lote');
    expect(tela.texto()).toContain('Fora da fila1');
  });
});
