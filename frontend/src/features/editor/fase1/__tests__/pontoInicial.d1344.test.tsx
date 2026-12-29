import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco, No } from '../../__tests__/domComFoco';
import { PlayerPanel } from '../PlayerPanel';
import { PontoInicialDoVideo } from '../pontoInicial';

// D-1344: quem vem da Pós ver um motivo da nota chega ao ponto dele, e não ao início do corte.

let buscas: number[] = [];
let limpar: (() => Promise<void>) | null = null;

beforeEach(() => {
  buscas = [];
  vi.stubGlobal('localStorage', { getItem: () => '200', setItem: () => undefined });
  Object.defineProperties(No.prototype, {
    readyState: { configurable: true, get: () => 4 },
    seeking: { configurable: true, get: () => true },
    paused: { configurable: true, get: () => true },
    currentTime: { configurable: true, get: () => buscas.at(-1) ?? 0, set: (seg: number) => void buscas.push(seg) },
    getContext: { configurable: true, value: () => null },
  });
});
afterEach(async () => {
  await limpar?.();
  limpar = null;
  for (const nome of ['readyState', 'seeking', 'paused', 'currentTime', 'getContext']) {
    delete (No.prototype as unknown as Record<string, unknown>)[nome];
  }
  vi.unstubAllGlobals();
});

async function abrir({ pontoInicial, posicaoKey }: { pontoInicial?: number; posicaoKey?: string }) {
  limpar = montarComFoco(
    <PontoInicialDoVideo value={pontoInicial}>
      <PlayerPanel src="live.mkv" inicioSeg={150} fimSeg={270} desvios={[]} posicaoKey={posicaoKey} />
    </PontoInicialDoVideo>,
  ).limpar;
  await assentar();
}

describe('D-1344 · o player abre no ponto pedido', () => {
  it('vai ao ponto, e não ao início do corte', async () => {
    await abrir({ pontoInicial: 212.5 });
    expect(buscas).toEqual([212.5]);
  });

  it('o ponto pedido vale mais que a posição guardada', async () => {
    await abrir({ pontoInicial: 212.5, posicaoKey: 'c1' });
    expect(buscas).toEqual([212.5]);
  });

  it('vai ao ponto mesmo que o ajuste do In/Out o tenha deixado fora do corte', async () => {
    await abrir({ pontoInicial: 300 });
    expect(buscas).toEqual([300]);
  });
});
