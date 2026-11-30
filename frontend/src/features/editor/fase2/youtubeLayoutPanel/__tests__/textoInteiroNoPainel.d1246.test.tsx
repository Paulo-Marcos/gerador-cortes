import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos, type No } from '@/components/ui/__tests__/domDeElementos';
import { ModoBlock } from '../components';
import { EscopoLadder } from '../EscopoLadder';

vi.mock('../../DefinirSplitButton', () => ({
  DefinirSplitButton: ({ label }: { label: string }) => <button type="button">{label}</button>,
}));
vi.mock('@/components/ui/tooltip', () => ({
  Tooltip: ({ children }: { children: ReactNode }) => children,
}));

// D-1246: no painel de layout de 274 px (janela de 1280), o texto do bloco Modo e da
// escada dividia a linha com as pílulas e o "Definir" e saía cortado ("↳ herdando
// do …", "Não definido — c…"); o título "Segmento (padrão)" não encolhia e passava por
// baixo do botão. O vitest não tem layout, então aqui fica travada a ESTRUTURA que
// garante o texto inteiro; a medida em pixels foi feita no navegador e está no PR.

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function montar(peca: ReactNode) {
  const tela = montarComElementos(<QueryClientProvider client={new QueryClient()}>{peca}</QueryClientProvider>);
  limpar = tela.limpar;
  await assentar();
  return tela;
}

const nada = () => undefined;
const classes = (no: No) => String(no.props.className ?? '').split(/\s+/);
const ehLinha = (no: No) => classes(no).includes('grid');

/** Do elemento que mostra o texto até a linha (a grade), sem incluir a linha. */
function ateALinha(tela: Awaited<ReturnType<typeof montar>>, texto: string): No[] {
  const [folha] = tela
    .achar((n) => n.textContent === texto)
    .filter((n) => !n.childNodes.some((f) => f.nodeType === 1 && f.textContent === texto));
  expect(folha, `"${texto}" não aparece sozinho num elemento`).toBeTruthy();
  const caminho: No[] = [];
  for (let atual: No | null = folha; atual && !ehLinha(atual); atual = atual.parentNode) caminho.push(atual);
  expect(caminho.at(-1)?.parentNode, `"${texto}" não está numa linha em grade`).toBeTruthy();
  return caminho;
}

/** Nada no caminho corta o texto: nem reticências, nem linha única, nem recorte. */
function inteiro(caminho: No[]) {
  const cortam = ['truncate', 'whitespace-nowrap', 'overflow-hidden', 'text-ellipsis', 'line-clamp-1'];
  return caminho.flatMap(classes).filter((c) => cortam.includes(c));
}

/** O texto ocupa a 2ª linha da grade, da coluna do texto até o fim: não divide largura com botão. */
function larguraToda(caminho: No[]) {
  const celula = caminho.at(-1)!;
  return classes(celula).includes('col-start-2') && classes(celula).includes('col-span-2');
}

async function escada() {
  return montar(
    <EscopoLadder
      modo="full"
      onAlternarModo={nada}
      escopoAtivo="corte"
      corteDefinido
      projetoDefinido={false}
      globalDefinido={false}
      segmentoPadraoDefinido={false}
      presetCorteNome={null}
      presetProjetoNome={null}
      presetGlobalNome={null}
      presetSegmentoPadraoNome={null}
      onDefinirCorte={nada}
      onDefinirProjeto={nada}
      onDefinirGlobal={nada}
      onDefinirSegmentoPadrao={nada}
      onPresetCorte={nada}
      onPresetProjeto={nada}
      onPresetGlobal={nada}
      onPresetSegmentoPadrao={nada}
      onResetSegmentoPadrao={nada}
      pendingProjeto={false}
      pendingGlobal={false}
    />,
  );
}

describe('escada de posicionamento no painel estreito (D-1246)', () => {
  it.each(['Não definido — cai para o próximo', 'Personalizado (não bate com preset salvo)', 'base das regiões'])(
    '"%s" sai inteiro, na largura toda da linha',
    async (texto) => {
      const caminho = ateALinha(await escada(), texto);

      expect(inteiro(caminho)).toEqual([]);
      expect(larguraToda(caminho)).toBe(true);
    },
  );

  it('o título quebra linha e fica numa coluna só dele, separada do "Definir"', async () => {
    const tela = await escada();
    const caminho = ateALinha(tela, 'Segmento (padrão)');
    const linha = caminho.at(-1)!.parentNode!;
    const celulaDoBotao = linha.childNodes.find((c) => c.textContent.includes('Definir'))!;

    expect(inteiro(caminho)).toEqual([]);
    expect(caminho.flatMap(classes)).not.toContain('flex-none');
    expect(celulaDoBotao).not.toBe(caminho.at(-1));
    expect(classes(linha)).toContain('gap-x-2');
  });
});

describe('bloco Modo no painel estreito (D-1246)', () => {
  async function bloco(herdando: boolean) {
    return montar(
      <ModoBlock
        modoCorte="full"
        onChangeModoCorte={nada}
        herdando={herdando}
        onResetCorte={herdando ? undefined : nada}
        tipoProjeto="compartilhada"
        origemTipoProjeto="projeto"
        onChangeTipoProjeto={nada}
        pendingProjeto={false}
      />,
    );
  }

  it.each([
    [true, '↳ herdando do Projeto: Compartilhada'],
    [false, 'sobrescrevendo o Projeto (Compartilhada)'],
    [true, 'padrão do projeto'],
  ])('herdando=%s: "%s" sai inteiro, abaixo das pílulas', async (herdando, texto) => {
    const caminho = ateALinha(await bloco(herdando), texto);

    expect(inteiro(caminho)).toEqual([]);
    expect(larguraToda(caminho)).toBe(true);
  });
});
