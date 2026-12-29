import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { rawEditorPath } from '@/features/post-production/postProductionNavigation';
import { FIRES_KEY } from '../useFires';
import { SincroniaDoTrecho } from '../SincroniaDoTrecho';

// A faixa de verdade contra um backend de mentira que guarda o que recebeu.
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { ajuste: {} as Record<string, unknown>, pedidos: [] as unknown[], falhar: false };
  globalThis.fetch = (async (pedido: Request) => {
    const responder = (corpo: unknown, status = 200) =>
      new Response(JSON.stringify(corpo), { status, headers: { 'content-type': 'application/json' } });
    if (estado.falhar) return responder({ detail: 'sem banco' }, 500);
    if (pedido.method === 'POST') return responder({ mudados: 2, mantidos: 0 });
    if (pedido.method === 'PUT') {
      const corpo = await pedido.json();
      estado.pedidos.push(corpo);
      const modo = corpo.atraso_ms === null ? 'automatico' : corpo.atraso_ms ? 'manual' : 'como_esta';
      estado.ajuste = { ...estado.ajuste, ...corpo, modo, bruto_mudou: false };
    }
    return responder(estado.ajuste);
  }) as typeof fetch;
  return estado;
});

let tela: Tela;
const abrir = async () => {
  tela = await montarDialogo(
    <MemoryRouter>
      <SincroniaDoTrecho corteId="c1" shortId="s1" />
    </MemoryRouter>,
    clienteSemRede((qc) => qc.setQueryData(FIRES_KEY, { fires: [{ corte_id: 'c1', projeto_id: 'p1' }] })),
  );
  await assentar();
};
const clicar = async (botao: string) => {
  await tela.disparar(tela.botao(botao), 'onClick');
  await assentar();
};
const tem = (botao: string) => tela.achar((n) => n.nodeName === 'BUTTON').some((n) => n.textContent === botao);

beforeEach(() =>
  Object.assign(h, {
    falhar: false,
    pedidos: [],
    ajuste: {
      modo: 'automatico',
      atraso_ms: null,
      alvo: 'webcam',
      maximo_ms: 1500,
      automatico: { situacao: 'corrige', atraso_ms: 700, pedacos: [] },
      caixa_da_webcam: { x: 0, y: 0, w: 1, h: 1 },
      outros: { mudam: 2, renderizados: 1 },
      bruto_mudou: false,
      video: null,
      video_desatualizado: false,
    },
  }),
);
afterEach(() => tela.limpar());

describe('RN-88: a faixa da sincronia do short', () => {
  it('fechada, só conta o que o automático fez', async () => {
    await abrir();
    expect(tela.texto()).toContain('a boca aparece cerca de 0,7 s depois da voz');
    expect(tem('+20 ms')).toBe(false);
  });

  it('cada toque soma sobre o anterior, a partir do automático', async () => {
    await abrir();
    await clicar('Acertar à mão');
    await clicar('+20 ms');
    await clicar('−100 ms');
    expect(h.pedidos).toEqual([
      { atraso_ms: 720, alvo: 'webcam' },
      { atraso_ms: 620, alvo: 'webcam' },
    ]);
    expect(tela.texto()).toContain('À mão: corrige a boca que aparece 620 ms depois da voz');
  });

  it('volta ao automático e deixa como está', async () => {
    await abrir();
    await clicar('Acertar à mão');
    expect(tem('Voltar ao automático')).toBe(false);
    await clicar('Deixar como está');
    expect(tela.texto()).toContain('Por escolha sua');
    await clicar('Voltar ao automático');
    expect(h.pedidos).toEqual([{ atraso_ms: 0, alvo: 'webcam' }, { atraso_ms: null, alvo: 'webcam' }]);
  });

  it('conferir o bruto novo repete o mesmo valor', async () => {
    Object.assign(h.ajuste, { modo: 'manual', atraso_ms: 200, alvo: 'imagem', bruto_mudou: true });
    await abrir();
    await clicar('Manter este ajuste');
    expect(h.pedidos).toEqual([{ atraso_ms: 200, alvo: 'imagem' }]);
    expect(tela.texto()).not.toContain('O bruto foi refeito');
  });

  it('leva aos outros shorts e diz quantos mudaram', async () => {
    Object.assign(h.ajuste, { modo: 'manual', atraso_ms: 200 });
    await abrir();
    await clicar('Acertar à mão');
    expect(tela.texto()).toContain('Muda 2 shorts deste corte. 1 já renderizado vai pedir novo render.');
    await clicar('Usar nos outros shorts do corte');
    expect(tela.texto()).toContain('2 shorts mudaram.');
  });

  it('a gravação que falha aparece, e o valor volta ao gravado', async () => {
    await abrir();
    await clicar('Acertar à mão');
    h.falhar = true;
    await tela.disparar(tela.botao('+100 ms'), 'onClick');
    h.falhar = false;
    await assentar();
    await assentar();
    expect(tela.texto()).toContain('Não gravou.');
    expect(tela.texto()).toContain('a boca aparece cerca de 0,7 s depois da voz');
  });

  it('oferece o caminho para acertar no corte', async () => {
    await abrir();
    await clicar('Acertar à mão');
    expect(tela.achar((n) => n.nodeName === 'A').map((n) => n.props.href)).toEqual([rawEditorPath('p1', 'c1')]);
  });
});
