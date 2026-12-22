import { resolve } from 'node:path';
import { createRef } from 'react';
import { PanelGroup, Panel, type ImperativePanelGroupHandle } from 'react-resizable-panels';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco } from '../../__tests__/domComFoco';
import { PainelComFaixaDoBruto } from '../FaixaDoBruto';

// O piso da linha do tempo sobe e desce com a janela e com os alertas do corte. A
// biblioteca de painéis aumenta o painel quando o mínimo sobe, mas não o devolve quando
// ele desce, e gravava o aumento por cima do tamanho que o operador tinha arrastado.
// Aqui a biblioteca é a DE VERDADE: o defeito mora no que ela faz com o mínimo.

const medida = vi.hoisted(() => ({ piso: 15, mudar: (_: number) => {} }));

// No Node ela resolve para a versão de servidor, que não roda efeito: vale a do navegador.
vi.mock('react-resizable-panels', async () => {
  const { createRequire } = await import('node:module');
  return createRequire(import.meta.url)(resolve('node_modules/react-resizable-panels/dist/react-resizable-panels.browser.cjs.js'));
});

vi.mock('../pisoDaLinhaDoTempo', async (original) => {
  const { useState } = await import('react');
  return {
    ...(await original<typeof import('../pisoDaLinhaDoTempo')>()),
    usePisoDaLinhaDoTempo: () => {
      const [piso, setPiso] = useState(medida.piso);
      medida.mudar = setPiso;
      return [{ current: null }, piso];
    },
  };
});

const CORTE = { inicio_seg: 0, fim_seg: 100, desvios: [] };
let guardado: Map<string, string>;
let limpar: (() => Promise<void>) | null = null;
let grupo = createRef<ImperativePanelGroupHandle>();

async function abrir() {
  grupo = createRef<ImperativePanelGroupHandle>();
  const tela = montarComFoco(
    <PanelGroup ref={grupo} direction="vertical">
      <Panel minSize={30} order={1} />
      <PainelComFaixaDoBruto defaultSize={35} minSize={15} order={2} corte={CORTE} audioOffsetMs={0}>
        <i />
      </PainelComFaixaDoBruto>
    </PanelGroup>,
  );
  limpar = tela.limpar;
  // A biblioteca acha o grupo pelo `dataset` e procura as alças dentro dele (não há nenhuma).
  const criar = tela.documento.createElement.bind(tela.documento);
  tela.documento.createElement = (tag: string) => {
    const no = Object.assign(criar(tag), { querySelector: () => null, querySelectorAll: () => [] });
    return Object.defineProperty(no, 'dataset', { get: () => ({ panelGroupId: no.getAttribute('data-panel-group-id') }) });
  };
  await assentar();
}

async function reabrir() {
  await limpar!();
  await abrir();
}

async function pisoVaiPara(piso: number) {
  medida.mudar(piso);
  await assentar();
}

/** O operador arrasta a divisória até a linha do tempo ocupar `tamanho`. */
async function arrastarAte(tamanho: number) {
  grupo.current!.setLayout([100 - tamanho, tamanho]);
  await assentar();
}

const tamanho = () => grupo.current!.getLayout()[1];

beforeEach(() => {
  medida.piso = 15;
  guardado = new Map();
  // A biblioteca confere que o grupo é um elemento; os do DOM mínimo contam como tal.
  vi.stubGlobal('HTMLElement', { [Symbol.hasInstance]: () => true });
  vi.stubGlobal('localStorage', {
    getItem: (chave: string) => guardado.get(chave) ?? null,
    setItem: (chave: string, valor: string) => void guardado.set(chave, valor),
  });
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

describe('o tamanho da linha do tempo quando o piso sobe e desce', () => {
  it('sem arrasto, volta ao padrão quando o piso desce', async () => {
    await abrir();
    expect(tamanho()).toBeCloseTo(35);

    await pisoVaiPara(56);
    expect(tamanho()).toBeCloseTo(56);

    await pisoVaiPara(28);
    expect(tamanho()).toBeCloseTo(35);
  });

  it('com arrasto, volta ao tamanho que o operador escolheu', async () => {
    await abrir();
    await arrastarAte(30);

    await pisoVaiPara(56);
    await pisoVaiPara(40);
    expect(tamanho()).toBeCloseTo(40);

    await pisoVaiPara(20);
    expect(tamanho()).toBeCloseTo(30);
  });

  it('o aumento que o piso causou não fica guardado: ao reabrir, vale o do operador', async () => {
    await abrir();
    await arrastarAte(30);
    await pisoVaiPara(56);

    await reabrir();

    expect(tamanho()).toBeCloseTo(30);
  });

  it('o piso não mexe em quem já é maior que ele', async () => {
    await abrir();
    await arrastarAte(60);
    await pisoVaiPara(45);

    expect(tamanho()).toBeCloseTo(60);
  });

  it('o arrasto feito com o piso alto também é escolha: fica guardado', async () => {
    await abrir();
    await pisoVaiPara(45);
    await arrastarAte(62);
    await pisoVaiPara(20);
    expect(tamanho()).toBeCloseTo(62);

    await reabrir();
    expect(tamanho()).toBeCloseTo(62);
  });

  it.each(['', 'abc', '-5', '250'])('valor guardado sem sentido (%j) cai no padrão', async (valor) => {
    await abrir();
    await arrastarAte(50);
    const chaves = [...guardado.keys()];
    expect(chaves).toHaveLength(1);
    guardado.set(chaves[0], valor);

    await reabrir();

    expect(tamanho()).toBeCloseTo(35);
  });
});
