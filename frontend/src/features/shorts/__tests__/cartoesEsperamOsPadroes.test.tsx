import { useState } from 'react';
import { QueryClient } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { ColunaDeDecisoes } from '../ColunaDeDecisoes';
import { usePadroesPorLer } from '../leiturasDosPadroes';
import type { ShortSugerido } from '../shortsApi';

// Os cartões ficam embaixo do bloco dos padrões. Antes de o bloco ter o tamanho final, mostrá-los
// faz o botão descer debaixo do ponteiro; e uma leitura quebrada não pode escondê-los para sempre.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { pedidos: [] as { url: string; soltar: (r: Response) => void }[] };
  globalThis.fetch = ((pedido: Request) =>
    new Promise<Response>((soltar) => {
      estado.pedidos.push({ url: pedido.url, soltar });
    })) as typeof fetch;
  return estado;
});

async function responderTudo(status = 200, menos?: string) {
  const agora = h.pedidos.filter((p) => !menos || !p.url.includes(menos));
  h.pedidos = h.pedidos.filter((p) => !agora.includes(p));
  for (const { soltar } of agora) soltar(new Response('{}', { status }));
  await assentar();
  await assentar();
}

const nada = () => undefined;
const short = { id: 's1', titulo: 'Trecho um', status: 'sugerido', score: 9, inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [], ajustes_palco: {}, recortes_palco: {} } as unknown as ShortSugerido;
const coluna = (carregando: boolean, falhaDaLista: Error | null = null) => (
  <ColunaDeDecisoes
    corteId="c1" shorts={[short]} emFocoId="s1" carregando={carregando} falhaDaLista={falhaDaLista} onTentarLista={nada}
    edicao={{ gravar: nada, ocupado: false } as unknown as Parameters<typeof ColunaDeDecisoes>[0]['edicao']}
    tempoAtual={0} duracaoRegua={60} onSelecionar={nada} onTocar={nada} onBorda={nada} onIr={nada}
    onDefinirPalco={nada} onEscreverGancho={nada} onEditarPalcoPadrao={nada} onEditarGanchoPadrao={nada}
  />
);

let mudarDeCorte: (id: string) => void;
function Leitura() {
  const [corteId, setCorteId] = useState('c1');
  mudarDeCorte = setCorteId;
  return <p>{usePadroesPorLer(corteId) ? 'por ler' : 'lidos'}</p>;
}

describe('os cartões esperam os padrões', () => {
  let tela: Tela;
  let qc: QueryClient;
  beforeEach(() => {
    h.pedidos = [];
    // Como no app: uma nova tentativa, que aqui não chega a acontecer sozinha.
    qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: 1, retryDelay: 60_000 } } });
  });
  afterEach(async () => {
    await tela.limpar();
    qc.clear();
  });

  it('a coluna só mostra os cartões depois de tudo o que fica acima deles', async () => {
    tela = await montarDialogo(coluna(false), qc);
    expect(tela.texto()).toContain('Carregando candidatos…');
    expect(tela.texto()).not.toContain('Trecho um');
    await responderTudo(500);
    expect(tela.texto()).toContain('Trecho um');
    expect(tela.texto()).not.toContain('Carregando candidatos…');
    await tela.limpar();

    tela = await montarDialogo(coluna(true), qc);
    expect(tela.texto()).toContain('Carregando candidatos…');
    expect(tela.texto()).not.toContain('Trecho um');
  });

  it('a lista que falhou diz só isso, mesmo com os padrões por ler', async () => {
    tela = await montarDialogo(coluna(false, new Error('caiu')), qc);
    expect(tela.texto()).toContain('Não consegui carregar os candidatos');
    expect(tela.texto()).not.toContain('Carregando candidatos…');
  });

  it('falta ler enquanto uma das leituras não respondeu', async () => {
    tela = await montarDialogo(<Leitura />, qc);
    expect(tela.texto()).toBe('por ler');
    await responderTudo(200, 'gancho-padrao');
    expect(tela.texto()).toBe('por ler');
    await responderTudo();
    expect(tela.texto()).toBe('lidos');
  });

  it('a leitura que falhou já respondeu, sem esperar a nova tentativa', async () => {
    tela = await montarDialogo(<Leitura />, qc);
    await responderTudo(500);
    expect(tela.texto()).toBe('lidos');
  });

  it('tentar de novo o que falhou não esconde os cartões outra vez', async () => {
    qc.setDefaultOptions({ queries: { staleTime: Infinity, retry: false } });
    tela = await montarDialogo(<Leitura />, qc);
    await responderTudo(500);
    void qc.refetchQueries();
    await assentar();
    expect(h.pedidos.length).toBeGreaterThan(0);
    expect(tela.texto()).toBe('lidos');
  });

  it('outro corte tem as próprias leituras a esperar', async () => {
    tela = await montarDialogo(<Leitura />, qc);
    await responderTudo();
    mudarDeCorte('c2');
    await assentar();
    expect(tela.texto()).toBe('por ler');
  });
});
