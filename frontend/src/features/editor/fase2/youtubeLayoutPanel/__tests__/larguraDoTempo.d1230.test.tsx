import { afterEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { assentar, montarComElementos, type No } from '@/components/ui/__tests__/domDeElementos';
import { segParaMmSs } from '../../../timeUtils';
import { RegionItem } from '../RegionItem';

vi.mock('../../DefinirSplitButton', () => ({ DefinirSplitButton: () => null }));
vi.mock('@/components/ui/tooltip', () => ({
  Tooltip: ({ children }: { children: ReactNode }) => children,
}));

// D-1230: no painel estreito da Pós o campo de tempo encolhia até sumir (área útil de
// −9 px a 1280 px de janela) e escondia o décimo, que é o que o ajuste fino muda. O
// projeto não tem navegador no vitest, então aqui fica travada a ESTRUTURA que garante
// a largura; a medida em pixels foi feita no navegador e está no PR.

/** O maior tempo que o campo mostra: três dígitos de minuto e o décimo. */
const MAIOR_TEMPO = segParaMmSs(999 * 60 + 59.9, true);

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function montarCartao() {
  const nada = () => undefined;
  const tela = montarComElementos(
    <ul>
      <RegionItem
        region={{ inicio: 5, fim: 42.3, modo: 'compartilhada' }}
        active={false}
        duration={600}
        presetEmUsoNome={null}
        onSeek={nada}
        onSeekTo={nada}
        onRemove={nada}
        onChangeInicio={nada}
        onChangeFim={nada}
        onChangeModo={nada}
        onClearOverride={nada}
        onAbrirPosicionamento={nada}
        onAplicarPresetSegmento={nada}
      />
    </ul>,
  );
  limpar = tela.limpar;
  await assentar();
  return tela;
}

const classes = (no: No) => String(no.props.className ?? '').split(/\s+/);

/** Do nó até o cartão (`<li>`), sem incluir o cartão. */
function ateOCartao(no: No): No[] {
  const caminho: No[] = [];
  for (let atual: No | null = no; atual && atual.nodeName !== 'LI'; atual = atual.parentNode) {
    caminho.push(atual);
  }
  return caminho;
}

async function pecas() {
  const tela = await montarCartao();
  const campo = (nome: string) => tela.achar((n) => n.props.name === nome)[0];
  const rotulos = tela.achar((n) => n.nodeName === 'LABEL');
  return { inicio: campo('inicio'), fim: campo('fim'), modo: campo('modo'), rotulos };
}

// Clicar num <label> aciona o primeiro controle de dentro dele. Com os botões ali, a
// linha do rótulo inteira recuava 0,1 s — e a linha agora ocupa a largura do painel.
describe('rótulo da borda do intervalo', () => {
  it.each([
    ['Início', 'inicio'],
    ['Fim', 'fim'],
  ] as const)('"%s" aponta para o campo, sem botão dentro', async (texto, nome) => {
    const tela = await pecas();
    const rotulo = tela.rotulos.find((no) => no.textContent === texto);

    expect(rotulo, `não há um <label> só com "${texto}"`).toBeTruthy();
    expect(rotulo!.todos().filter((no) => no.nodeName === 'BUTTON')).toEqual([]);
    expect(rotulo!.props.htmlFor).toBeTruthy();
    expect(rotulo!.props.htmlFor).toBe(tela[nome].props.id);
  });
});

describe('largura do campo de tempo do intervalo', () => {
  it.each(['inicio', 'fim'] as const)(
    'o campo "%s" reserva os dígitos do maior tempo, mais o recuo e a borda',
    async (borda) => {
      const campo = (await pecas())[borda];
      const minima = classes(campo)
        .map((c) => /^min-w-\[calc\((\d+)ch\+(\d+)px\)\]$/.exec(c))
        .find((achado) => achado !== null);

      expect(minima, `sem largura mínima por conteúdo: ${campo.props.className}`).toBeTruthy();
      // fonte mono: 1ch é um dígito exato
      expect(classes(campo)).toContain('num');
      expect(Number(minima![1])).toBeGreaterThanOrEqual(MAIOR_TEMPO.length);
      // px-2 (8 px de cada lado) e 1 px de borda de cada lado
      expect(classes(campo)).toContain('px-2');
      expect(Number(minima![2])).toBeGreaterThanOrEqual(2 * 8 + 2 * 1);
    },
  );

  it.each(['inicio', 'fim'] as const)(
    'nada entre o campo "%s" e o cartão deixa a coluna encolher abaixo do conteúdo',
    async (borda) => {
      const campo = (await pecas())[borda];
      const apertam = ateOCartao(campo).filter((no) => classes(no).includes('min-w-0'));
      expect(apertam.map((no) => no.props.className)).toEqual([]);
    },
  );

  it('Início e Fim dividem uma linha que quebra, sem o Modo disputando a largura', async () => {
    const { inicio, fim, modo } = await pecas();
    const linha = ateOCartao(inicio).find((no) => ateOCartao(fim).includes(no))!;

    expect(classes(linha)).toContain('flex');
    expect(classes(linha)).toContain('flex-wrap');
    expect(ateOCartao(modo)).not.toContain(linha);
  });
});
