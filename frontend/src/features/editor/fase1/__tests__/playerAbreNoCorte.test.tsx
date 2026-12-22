import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Desvio } from '@/types/models';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco, No } from '../../__tests__/domComFoco';
import { PlayerPanel } from '../PlayerPanel';

// O player só ia ao corte ao ouvir o `loadedmetadata`. Quando os metadados chegavam antes de
// ele começar a ouvir, o aviso já tinha passado, e o vídeo (com a onda, que o segue) ficava no
// segundo 0. O painel de verdade monta sobre um <video> falso, e o teste escolhe a ordem.

type Ouvinte = () => void;
type Props = Partial<Parameters<typeof PlayerPanel>[0]>;

const INICIO = 150;
const FIM = 270;
const TRECHO = { inicio_hms: '00:03:00', fim_hms: '00:03:10', motivo: '' } as Desvio;

/** O que o navegador sabe da mídia. `buscas` é cada ida a um instante, na ordem. */
const midia = { readyState: 0, seeking: false, tempo: 0, buscas: [] as number[] };
/** Em que instante o vídeo estava quando o fundo do palco copiou o quadro. */
let quadrosCopiados: number[] = [];
let ouvintes: Map<string, Set<Ouvinte>>;
let guardado: Record<string, string>;
let mudar: (props: Props) => Promise<void>;
let limpar: (() => Promise<void>) | null = null;

function avisar(tipo: string) {
  for (const ouvinte of [...(ouvintes.get(tipo) ?? [])]) ouvinte();
}

function metadadosChegam() {
  midia.readyState = 4;
  avisar('loadedmetadata');
}

function videoAndaAte(segundo: number) {
  midia.tempo = segundo;
  avisar('timeupdate');
}

/** Trocar o `src` faz o navegador recomeçar a carga na hora, do zero. */
function navegadorRecomecaACarga() {
  Object.assign(midia, { readyState: 0, tempo: 0 });
}

async function abrir(iniciais: Props = {}) {
  function Tela() {
    const [props, setProps] = useState<Props>(iniciais);
    mudar = async (novas) => {
      setProps((atuais) => ({ ...atuais, ...novas }));
      await assentar();
    };
    return <PlayerPanel src="live.mkv" inicioSeg={INICIO} fimSeg={FIM} desvios={[]} posicaoKey="c1" {...props} />;
  }
  limpar = montarComFoco(<Tela />).limpar;
  await assentar();
}

beforeEach(() => {
  Object.assign(midia, { readyState: 0, seeking: false, tempo: 0, buscas: [] });
  quadrosCopiados = [];
  ouvintes = new Map();
  guardado = {};
  vi.stubGlobal('localStorage', {
    getItem: (chave: string) => guardado[chave] ?? null,
    setItem: (chave: string, valor: string) => void (guardado[chave] = valor),
  });
  // Só os ouvintes do painel: o React também ouve a mídia, mas passa o terceiro argumento.
  vi.spyOn(No.prototype, 'addEventListener').mockImplementation((...args: unknown[]) => {
    const [tipo, ouvinte, opcoes] = args as [string, Ouvinte, unknown];
    if (opcoes === undefined) ouvintes.set(tipo, (ouvintes.get(tipo) ?? new Set()).add(ouvinte));
  });
  vi.spyOn(No.prototype, 'removeEventListener').mockImplementation((...args: unknown[]) => {
    const [tipo, ouvinte] = args as [string, Ouvinte];
    ouvintes.get(tipo)?.delete(ouvinte);
  });
  Object.defineProperties(No.prototype, {
    readyState: { configurable: true, get: () => midia.readyState },
    seeking: { configurable: true, get: () => midia.seeking },
    paused: { configurable: true, get: () => true },
    videoWidth: { configurable: true, get: () => 1920 },
    videoHeight: { configurable: true, get: () => 1080 },
    currentTime: {
      configurable: true,
      get: () => midia.tempo,
      set: (segundo: number) => {
        Object.assign(midia, { tempo: segundo, seeking: true });
        midia.buscas.push(segundo);
      },
    },
    getContext: { configurable: true, value: () => ({ drawImage: () => quadrosCopiados.push(midia.tempo) }) },
  });
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  for (const nome of ['readyState', 'seeking', 'paused', 'videoWidth', 'videoHeight', 'currentTime', 'getContext']) {
    delete (No.prototype as unknown as Record<string, unknown>)[nome];
  }
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('metadados já carregados quando o player monta', () => {
  beforeEach(() => {
    midia.readyState = 4;
  });

  it('abre no início do corte', async () => {
    await abrir();
    expect(midia.buscas).toEqual([INICIO]);
  });

  it('abre na posição salva do corte (D-409)', async () => {
    guardado['bruto:posicao:c1'] = '200';
    await abrir();
    expect(midia.buscas).toEqual([200]);
  });

  it('sem posicaoKey, que é como o editor monta hoje, abre no início do corte', async () => {
    await abrir({ posicaoKey: undefined });
    expect(midia.buscas).toEqual([INICIO]);
  });

  it('só os metadados, sem quadro ainda (readyState 1): já vai ao início do corte', async () => {
    midia.readyState = 1;
    await abrir();
    expect(midia.buscas).toEqual([INICIO]);
  });

  it('o fundo do palco espera o quadro do corte, em vez de copiar o do segundo 0', async () => {
    await abrir();
    expect(quadrosCopiados).toEqual([]);
    midia.seeking = false;
    avisar('seeked');
    expect(quadrosCopiados).toEqual([INICIO]);
  });
});

describe('metadados chegam depois (como já era)', () => {
  it('espera por eles e só então vai ao início do corte', async () => {
    await abrir();
    expect(midia.buscas).toEqual([]);
    metadadosChegam();
    expect(midia.buscas).toEqual([INICIO]);
  });

  it('vai à posição salva do corte (D-409)', async () => {
    guardado['bruto:posicao:c1'] = '200';
    await abrir();
    metadadosChegam();
    expect(midia.buscas).toEqual([200]);
  });

  it('borda ajustada antes de eles chegarem: vale o início novo', async () => {
    await abrir();
    await mudar({ inicioSeg: 160 });
    metadadosChegam();
    expect(midia.buscas).toEqual([160]);
  });
});

describe('depois de aberto, editar o corte não move o vídeo', () => {
  const edicoes: [string, Props][] = [
    ['marcar um trecho', { desvios: [TRECHO] }],
    ['arrastar o início do corte', { inicioSeg: 140 }],
    ['pôr o início depois de onde o vídeo está', { inicioSeg: 230 }],
    ['arrastar o fim do corte', { fimSeg: 300 }],
    ['ligar o "sem cortes"', { smartPlay: true }],
  ];

  describe.each([
    ['metadados já carregados', 4],
    ['metadados chegaram depois', 0],
  ])('%s', (_ordem, readyState) => {
    it.each(edicoes)('%s', async (_nome, edicao) => {
      midia.readyState = readyState;
      await abrir();
      if (readyState === 0) metadadosChegam();
      videoAndaAte(222);
      midia.buscas = [];

      await mudar(edicao);

      expect(midia.buscas).toEqual([]);
      expect(midia.tempo).toBe(222);
    });
  });
});

describe('outro corte ou outro vídeo', () => {
  it('outro corte no mesmo vídeo: vai ao início do corte novo', async () => {
    midia.readyState = 4;
    await abrir();
    videoAndaAte(222);
    await mudar({ posicaoKey: 'c2', inicioSeg: 600, fimSeg: 700 });
    expect(midia.buscas).toEqual([INICIO, 600]);
  });

  it('voltar ao primeiro corte retoma de onde ele parou (D-409)', async () => {
    midia.readyState = 4;
    await abrir();
    videoAndaAte(222);
    await mudar({ posicaoKey: 'c2', inicioSeg: 600, fimSeg: 700 });
    await mudar({ posicaoKey: 'c1', inicioSeg: INICIO, fimSeg: FIM });
    expect(midia.buscas).toEqual([INICIO, 600, 222]);
  });

  it('outro vídeo: espera os metadados dele antes de ir ao corte', async () => {
    midia.readyState = 4;
    await abrir();
    navegadorRecomecaACarga();
    await mudar({ src: 'outra.mkv' });
    expect(midia.buscas).toEqual([INICIO]);
    metadadosChegam();
    expect(midia.buscas).toEqual([INICIO, INICIO]);
  });
});
