import { useRef, useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { PlayerDoBruto } from '../PlayerDoBruto';
import { useUltimoPlano } from '../relerOPlano';
import type { ShortSugerido } from '../shortsApi';
import { useEdicaoDoShort } from '../useEdicaoDoShort';
import { shortsDoCorteKey, usePalcoDoShort, useShortsDoCorte } from '../useShortsDoCorte';

// "Sumiu a prévia do short enquanto eu edito." Montar o palco pode levar segundos (RN-62), e cada
// gravação cancelava a leitura em andamento: sem parar de editar, a prévia não chegava nunca.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = {
    recortes: [{}] as object[],
    leituras: [] as ((status?: number) => void)[],
    gravacoes: [] as (() => void)[],
  };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method !== 'GET') {
      return new Promise<Response>((pronto) => estado.gravacoes.push(() => pronto(new Response('{}', { status: 200 }))));
    }
    const trecho = /\/shorts\/([^/]+)\/palco$/.exec(pedido.url)?.[1];
    if (!trecho) return new Promise<Response>(() => {});
    return new Promise<Response>((pronto) => {
      const responder = (status = 200) =>
        pronto(new Response(JSON.stringify({ trecho, n: estado.leituras.length, recortes: estado.recortes }), { status }));
      estado.leituras.push(responder);
    });
  }) as typeof fetch;
  return estado;
});

vi.mock('../PalcoPrevia', () => ({
  PalcoPrevia: ({ plano }: { plano: { trecho: string } }) => <b>{`prévia de ${plano.trecho}`}</b>,
}));

const marcar = vi.fn();

function Mesa() {
  const [emFoco, setEmFoco] = useState('s1');
  const video = useRef<HTMLVideoElement>(null);
  const shorts = useShortsDoCorte('c1').data?.shorts as ShortSugerido[];
  const short = shorts.find((s) => s.id === emFoco)!;
  const edicao = useEdicaoDoShort('c1', shorts);
  const leitura = usePalcoDoShort(short.id, short.arranjo_palco);
  const plano = useUltimoPlano(short.id, leitura.data, leitura);
  const temPalco = (plano?.recortes.length ?? 0) > 0;
  return (
    <>
      <button type="button" onClick={() => edicao.gravar(short.id, { inicio_seg: short.inicio_seg + 1 })}>borda</button>
      <button type="button" onClick={() => edicao.gravar(short.id, { arranjo_palco: 'dividida' })}>arranjo</button>
      <button type="button" onClick={() => setEmFoco('s2')}>outro trecho</button>
      <PlayerDoBruto
        corteId="c1" video={video} dimensoes={{ largura: 1920, altura: 1080 }} emQuadro={short} temPalco={temPalco}
        palcoNaTela={temPalco} planoNaTela={plano} leitura={leitura} onMarcarJanela={marcar} legenda={null}
        onMetadados={vi.fn()} onTempo={vi.fn()} aoBuscar={vi.fn()}
      />
    </>
  );
}

let tela: Tela;
const clicar = (rotulo: string) => tela.disparar(tela.botao(rotulo), 'onClick');
const responderLeitura = async (status?: number) => {
  h.leituras.shift()?.(status);
  await assentar();
};
const gravar = async (rotulo: string) => {
  await clicar(rotulo);
  h.gravacoes.shift()?.();
  await assentar();
};
const abrir = async (palcoPadrao = '') => {
  const base = { arranjo_palco: 'cheia', inicio_seg: 0, fim_seg: 60 };
  tela = await montarDialogo(
    <Mesa />,
    clienteSemRede((qc) => {
      qc.setQueryData(shortsDoCorteKey('c1'), { shorts: [{ ...base, id: 's1' }, { ...base, id: 's2' }] });
      qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: palcoPadrao, disponiveis: [{ id: 'p1', nome: 'Laranja' }] });
    }),
  );
};

beforeEach(() => Object.assign(h, { recortes: [{}], leituras: [], gravacoes: [] }));
afterEach(async () => {
  marcar.mockReset();
  await tela.limpar();
});

describe('a prévia do trecho que ainda não tinha palco lido', () => {
  it('chega com a primeira leitura, por mais que se grave enquanto ela não vem', async () => {
    await abrir();
    for (let i = 0; i < 4; i += 1) await gravar('borda');
    expect(h.leituras).toHaveLength(1);
    await responderLeitura();
    expect(tela.texto()).toContain('prévia de s1');
  });

  it('é relida uma vez só, porque a primeira leitura é de antes das gravações', async () => {
    await abrir();
    for (let i = 0; i < 4; i += 1) await gravar('borda');
    await responderLeitura();
    expect(h.leituras).toHaveLength(1);
  });

  it('se ela falha depois de se gravar, tenta de novo sozinha', async () => {
    await abrir();
    await gravar('borda');
    await responderLeitura(500);
    expect(h.leituras).toHaveLength(1);
    await responderLeitura();
    expect(tela.texto()).toContain('prévia de s1');
  });

  it('diz que está montando enquanto não vem', async () => {
    await abrir();
    expect(tela.texto()).toContain('Montando o palco…');
    await responderLeitura();
    expect(tela.texto()).not.toContain('Montando');
  });
});

describe('a prévia que já estava na tela', () => {
  it('continua ao trocar o arranjo, avisando que o novo está a caminho', async () => {
    await abrir();
    await responderLeitura();
    await gravar('arranjo');
    expect(tela.texto()).toContain('prévia de s1');
    expect(tela.texto()).toContain('montando o palco novo…');
    await responderLeitura();
    expect(tela.texto()).toContain('como vai sair');
  });

  it('não vale para outro trecho: mostraria o palco errado', async () => {
    await abrir();
    await responderLeitura();
    await clicar('outro trecho');
    expect(tela.texto()).not.toContain('prévia de s1');
    expect(tela.texto()).toContain('Montando o palco…');
    await responderLeitura();
    expect(tela.texto()).toContain('prévia de s2');
  });
});

describe('sem prévia para mostrar, a tela diz o motivo', () => {
  it('a leitura falhou: diz e deixa tentar de novo', async () => {
    await abrir();
    await responderLeitura(500);
    expect(tela.texto()).toContain('Não consegui ler o palco deste trecho.');
    await clicar('Tentar de novo');
    await responderLeitura();
    expect(tela.texto()).toContain('prévia de s1');
  });

  it('o palco do corte não tem janela: diz qual é e leva a ele', async () => {
    h.recortes = [];
    await abrir('p1');
    await responderLeitura();
    expect(tela.texto()).toContain('O palco “Laranja” não tem janela marcada');
    await clicar('Marcar no palco do corte');
    expect(marcar).toHaveBeenCalledExactlyOnceWith('p1');
  });

  it('sem palco padrão no corte, leva ao palco do trecho', async () => {
    h.recortes = [];
    await abrir();
    await responderLeitura();
    expect(tela.texto()).toContain('Nenhuma janela marcada neste trecho');
    await clicar('Marcar neste trecho');
    expect(marcar).toHaveBeenCalledExactlyOnceWith(null);
  });
});
