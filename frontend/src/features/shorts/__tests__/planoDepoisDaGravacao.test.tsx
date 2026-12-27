import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { ShortSugerido } from '../shortsApi';
import { useEdicaoDoShort } from '../useEdicaoDoShort';
import { shortsDoCorteKey, usePalcoDoShort, useShortsDoCorte } from '../useShortsDoCorte';

// O plano desenhado sai do BANCO, e a mudança do trecho aparece na tela antes de chegar lá.
// Plano lido no meio da gravação é o do palco anterior: mostrá-lo faria o próximo ajuste de
// tamanho partir das janelas erradas.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = {
    banco: 'cheia',
    leituras: [] as (() => void)[],
    gravacoes: [] as ((status?: number) => void)[],
  };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method === 'GET') {
      if (!pedido.url.endsWith('/shorts/s1/palco')) return new Promise<Response>(() => {});
      // O servidor lê o banco quando o pedido chega, e responde quando o teste quiser.
      const corpo = JSON.stringify({ arranjo: estado.banco });
      return new Promise<Response>((pronto) => estado.leituras.push(() => pronto(new Response(corpo, { status: 200 }))));
    }
    const { arranjo_palco } = JSON.parse(await pedido.text());
    return new Promise<Response>((pronto) => {
      estado.gravacoes.push((status = 200) => {
        if (status === 200 && arranjo_palco !== undefined) estado.banco = arranjo_palco;
        pronto(new Response('{}', { status }));
      });
    });
  }) as typeof fetch;
  return estado;
});

function Mesa() {
  const short = useShortsDoCorte('c1').data?.shorts[0] as ShortSugerido;
  const edicao = useEdicaoDoShort('c1', [short]);
  const plano = usePalcoDoShort('s1', short.arranjo_palco).data;
  return (
    <>
      <button type="button" onClick={() => edicao.gravar('s1', { arranjo_palco: 'dividida' })}>trocar</button>
      <button type="button" onClick={() => edicao.gravar('s1', { legenda_y: 30 })}>legenda</button>
      <button type="button" onClick={edicao.desfazer}>desfazer</button>
      <output>{`trecho=${short.arranjo_palco} plano=${plano?.arranjo ?? 'nenhum'}`}</output>
    </>
  );
}

let tela: Tela;
const clicar = (rotulo: string) => tela.disparar(tela.botao(rotulo), 'onClick');
const responderLeituras = async () => {
  h.leituras.splice(0).forEach((responder) => responder());
  await assentar();
};
const responderGravacao = async (status?: number) => {
  h.gravacoes.shift()?.(status);
  await assentar();
};

beforeEach(async () => {
  Object.assign(h, { banco: 'cheia', leituras: [], gravacoes: [] });
  const short = { id: 's1', arranjo_palco: 'cheia', legenda_y: 80, inicio_seg: 0, fim_seg: 9 };
  tela = await montarDialogo(
    <Mesa />,
    clienteSemRede((qc) => qc.setQueryData(shortsDoCorteKey('c1'), { shorts: [short] })),
  );
  await responderLeituras();
  expect(tela.texto()).toContain('trecho=cheia plano=cheia');
});
afterEach(() => tela.limpar());

describe('o plano depois de trocar o arranjo', () => {
  it('a leitura responde depois da gravação: a tela fica com o plano novo', async () => {
    await clicar('trocar');
    await responderGravacao();
    await responderLeituras();
    expect(tela.texto()).toContain('trecho=dividida plano=dividida');
  });

  it('a leitura responde antes da gravação: o plano do arranjo anterior nunca vale para o novo', async () => {
    await clicar('trocar');
    await responderLeituras();
    expect(tela.texto()).not.toContain('plano=cheia');
    await responderGravacao();
    expect(tela.texto()).not.toContain('plano=cheia');
    await responderLeituras();
    expect(tela.texto()).toContain('plano=dividida');
  });

  it('desfazer a troca traz de volta o plano do arranjo de antes', async () => {
    await clicar('trocar');
    await responderGravacao();
    await responderLeituras();
    await clicar('desfazer');
    await responderGravacao();
    await responderLeituras();
    expect(tela.texto()).toContain('trecho=cheia plano=cheia');
  });

  it('a gravação que falha deixa o trecho e o plano como estavam', async () => {
    await clicar('trocar');
    await responderGravacao(500);
    await responderLeituras();
    expect(tela.texto()).toContain('trecho=cheia plano=cheia');
  });

  it('o que não muda o arranjo mantém o plano na tela enquanto grava, e o relê depois', async () => {
    await clicar('legenda');
    expect(tela.texto()).toContain('plano=cheia');
    await responderGravacao();
    expect(h.leituras).toHaveLength(1);
  });

  it('a leitura que saiu antes do gesto não fica valendo depois dele', async () => {
    await clicar('legenda');
    await responderGravacao();
    const velha = h.leituras.splice(0);
    await clicar('legenda');
    h.banco = 'mudou';
    await responderGravacao();
    velha.forEach((responder) => responder());
    await assentar();
    await responderLeituras();
    expect(tela.texto()).toContain('plano=mudou');
  });
});
