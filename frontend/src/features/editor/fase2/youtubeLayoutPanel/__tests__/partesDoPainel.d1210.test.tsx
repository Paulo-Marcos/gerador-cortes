import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos, type No } from '@/components/ui/__tests__/domDeElementos';
import type { YoutubeLayoutRegion } from '@/shared/palco/youtubeLayout';
import { EscopoLadder } from '../EscopoLadder';
import { RegionItem } from '../RegionItem';
import { TimeField } from '../TimeField';

// A bolha do Tooltip e o menu do "Definir" são portais do Radix, que pedem um DOM de
// verdade; os gestos testados aqui ficam fora deles.
vi.mock('../../DefinirSplitButton', () => ({
  DefinirSplitButton: ({ label }: { label: string }) => <button type="button">{label}</button>,
}));
vi.mock('@/components/ui/tooltip', () => ({
  Tooltip: ({ children }: { children: ReactNode }) => children,
}));

// D-1210: `components.tsx` foi dividido por assunto. Estes testes fixam o que a tela
// faz com cada peça que mudou de arquivo — passavam antes da divisão e seguem iguais.

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function montar(peca: ReactNode) {
  const tela = montarComElementos(
    <QueryClientProvider client={new QueryClient()}>
      {peca}
    </QueryClientProvider>,
  );
  limpar = tela.limpar;
  await assentar();
  return tela;
}

type Tela = Awaited<ReturnType<typeof montar>>;
const rotulado = (tela: Tela, rotulo: string): No => {
  const [no] = tela.achar((n) => n.props['aria-label'] === rotulo);
  if (!no) throw new Error(`não achei "${rotulo}"; a tela diz: ${tela.texto()}`);
  return no;
};

const REGIAO: YoutubeLayoutRegion = { inicio: 5, fim: 42.3, modo: 'compartilhada' };

async function intervalo(props: Partial<Parameters<typeof RegionItem>[0]> = {}) {
  const chamadas = {
    onSeek: vi.fn(),
    onSeekTo: vi.fn(),
    onRemove: vi.fn(),
    onChangeInicio: vi.fn(),
    onChangeFim: vi.fn(),
    onChangeModo: vi.fn(),
    onClearOverride: vi.fn(),
    onAbrirPosicionamento: vi.fn(),
    onAplicarPresetSegmento: vi.fn(),
  };
  const tela = await montar(
    <ul>
      <RegionItem
        region={REGIAO}
        active={false}
        duration={600}
        presetEmUsoNome={null}
        {...chamadas}
        {...props}
      />
    </ul>,
  );
  return { tela, ...chamadas };
}

/** Entra no campo, troca o texto e sai — o gesto que grava. */
async function digitarTempo(tela: Tela, rotulo: string, texto: string) {
  await tela.disparar(rotulado(tela, rotulo), 'onFocus');
  await tela.digitar(rotulado(tela, rotulo), texto);
  await tela.disparar(rotulado(tela, rotulo), 'onBlur');
}

const INICIO = 'Início do intervalo (mm:ss)';
const FIM = 'Fim do intervalo (mm:ss)';

describe('campo de tempo do intervalo', () => {
  it('mostra o tempo em mm:ss com décimo, em cada borda', async () => {
    const { tela } = await intervalo();
    expect(rotulado(tela, INICIO).props.value).toBe('00:05.0');
    expect(rotulado(tela, FIM).props.value).toBe('00:42.3');
    expect(rotulado(tela, INICIO).props.name).toBe('inicio');
    expect(rotulado(tela, FIM).props.name).toBe('fim');
  });

  it.each([
    ['7.5', 7.5],
    ['1:07.5', 67.5],
    ['1:02:03', 3723],
    ['  12  ', 12],
  ])('ao sair do campo grava %j como %s segundos', async (texto, segundos) => {
    const { tela, onChangeInicio, onChangeFim } = await intervalo();
    await digitarTempo(tela, INICIO, texto);
    expect(onChangeInicio).toHaveBeenCalledExactlyOnceWith(segundos);
    expect(onChangeFim).not.toHaveBeenCalled();
  });

  it.each(['', '   ', 'xx', '1:xx', '1:2:3:4'])(
    'texto que não é tempo (%j) não grava e o campo volta ao valor da região',
    async (texto) => {
      const { tela, onChangeFim } = await intervalo();
      await digitarTempo(tela, FIM, texto);
      expect(onChangeFim).not.toHaveBeenCalled();
      expect(rotulado(tela, FIM).props.value).toBe('00:42.3');
    },
  );

  it('Enter sai do campo, que é quem grava', async () => {
    const { tela } = await intervalo();
    const blur = vi.fn();
    await tela.disparar(rotulado(tela, INICIO), 'onKeyDown', {
      key: 'Enter',
      currentTarget: { blur },
    });
    await tela.disparar(rotulado(tela, INICIO), 'onKeyDown', {
      key: 'a',
      currentTarget: { blur },
    });
    expect(blur).toHaveBeenCalledTimes(1);
  });
});

describe('campo de tempo quando o valor muda por fora', () => {
  /** O dono do valor: o botão muda os segundos sem passar pelo campo. */
  function ComValorDeFora() {
    const [segundos, setSegundos] = useState(10);
    return (
      <>
        <button type="button" onClick={() => setSegundos((s) => s + 1)}>
          somar
        </button>
        <TimeField campo="inicio" valueSeg={segundos} ariaLabel={INICIO} onCommit={() => undefined} />
      </>
    );
  }

  it('fora de edição, o campo acompanha o valor', async () => {
    const tela = await montar(<ComValorDeFora />);
    await tela.disparar(tela.botao('somar'), 'onClick');
    expect(rotulado(tela, INICIO).props.value).toBe('00:11.0');
  });

  it('durante a edição, o que se digita não é atropelado', async () => {
    const tela = await montar(<ComValorDeFora />);
    await tela.disparar(rotulado(tela, INICIO), 'onFocus');
    await tela.digitar(rotulado(tela, INICIO), '0:4');
    await tela.disparar(tela.botao('somar'), 'onClick');
    expect(rotulado(tela, INICIO).props.value).toBe('0:4');
  });
});

describe('cartão de intervalo', () => {
  it.each([
    ['Avançar início 0,1s e ver o quadro', 'onChangeInicio', 5.1],
    ['Recuar início 0,1s e ver o quadro', 'onChangeInicio', 4.9],
    ['Avançar fim 0,1s e ver o quadro', 'onChangeFim', 42.4],
    ['Recuar fim 0,1s e ver o quadro', 'onChangeFim', 42.2],
  ] as const)('"%s" grava a borda e leva o player até ela', async (rotulo, grava, segundos) => {
    const chamadas = await intervalo();
    await chamadas.tela.disparar(rotulado(chamadas.tela, rotulo), 'onClick');
    expect(chamadas[grava]).toHaveBeenCalledExactlyOnceWith(segundos);
    expect(chamadas.onSeekTo).toHaveBeenCalledExactlyOnceWith(segundos);
  });

  it('na beirada do vídeo o ajuste não grava de novo, mas ainda mostra o quadro', async () => {
    const { tela, onChangeInicio, onSeekTo } = await intervalo({
      region: { ...REGIAO, inicio: 0 },
    });
    await tela.disparar(rotulado(tela, 'Recuar início 0,1s e ver o quadro'), 'onClick');
    expect(onChangeInicio).not.toHaveBeenCalled();
    expect(onSeekTo).toHaveBeenCalledExactlyOnceWith(0);
  });

  it('trocar o modo e remover o intervalo avisam o painel', async () => {
    const { tela, onChangeModo, onRemove } = await intervalo();
    const [modo] = tela.achar((n) => n.nodeName === 'SELECT');
    await tela.digitar(modo, 'full');
    expect(onChangeModo).toHaveBeenCalledExactlyOnceWith('full');
    await tela.disparar(rotulado(tela, 'Remover intervalo'), 'onClick');
    expect(onRemove).toHaveBeenCalledTimes(1);
  });

  it('sem posicionamento próprio, diz que herda do corte e não oferece reverter', async () => {
    const { tela } = await intervalo();
    expect(tela.texto()).toContain('Herda do corte');
    expect(tela.texto()).not.toContain('personalizado');
    expect(tela.texto()).not.toContain('Reverter');
  });

  it.each([
    ['compartilhada', { compartilhada: { telas: 2 as const } }],
    ['full', { full: { crop: { x: 0, y: 0, w: 1, h: 1 } } }],
  ] as const)('com posicionamento próprio (%s), marca e deixa reverter', async (modo, proprio) => {
    const { tela, onClearOverride } = await intervalo({ region: { ...REGIAO, modo, ...proprio } });
    expect(tela.texto()).toContain('personalizado');
    expect(tela.texto()).toContain('Personalizado neste segmento (não bate com preset salvo)');
    await tela.disparar(tela.botao('Reverter'), 'onClick');
    expect(onClearOverride).toHaveBeenCalledTimes(1);
  });

  it('o preset que bate com o intervalo é citado pelo nome', async () => {
    const { tela } = await intervalo({ presetEmUsoNome: 'Duas telas' });
    expect(tela.texto()).toContain('Preset: Duas telas');
    expect(tela.texto()).not.toContain('Herda do corte');
  });
});

describe('escada de posicionamento', () => {
  async function escada(props: Partial<Parameters<typeof EscopoLadder>[0]> = {}) {
    const nada = () => undefined;
    const chamadas = { onAlternarModo: vi.fn(), onResetSegmentoPadrao: vi.fn() };
    const tela = await montar(
      <EscopoLadder
        modo="full"
        escopoAtivo="default"
        corteDefinido={false}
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
        pendingProjeto={false}
        pendingGlobal={false}
        {...chamadas}
        {...props}
      />,
    );
    return { tela, ...chamadas };
  }

  it('lista os quatro escopos do mais específico ao mais geral', async () => {
    const { tela } = await escada();
    const texto = tela.texto();
    const posicoes = ['Segmento (padrão)', 'Corte', 'Projeto', 'Global'].map((t) =>
      texto.indexOf(t, texto.indexOf('o primeiro definido vence')),
    );
    expect(posicoes.every((p) => p > -1)).toBe(true);
    expect(posicoes).toEqual([...posicoes].sort((a, b) => a - b));
    expect(texto).toContain('nenhum escopo definido — usando o fallback da aplicação');
    expect(texto).not.toContain('em uso');
  });

  it('o atalho do cabeçalho troca para o outro modo', async () => {
    const { tela, onAlternarModo } = await escada({ modo: 'compartilhada' });
    const [atalho] = tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent === 'COMP.');
    await tela.disparar(atalho, 'onClick');
    expect(onAlternarModo).toHaveBeenCalledExactlyOnceWith('full');
  });

  it('só o escopo vencedor leva o selo "em uso" e o resumo diz de onde vem', async () => {
    const { tela } = await escada({
      escopoAtivo: 'projeto',
      projetoDefinido: true,
      presetProjetoNome: 'Mesa',
      corteDefinido: true,
    });
    expect(tela.texto().match(/em uso/g)).toHaveLength(1);
    expect(tela.texto()).toContain('Preset: Mesa');
    expect(tela.texto()).toContain('Personalizado (não bate com preset salvo)');
    expect(tela.texto()).not.toContain('fallback da aplicação');
  });

  it('limpar só existe no segmento padrão, e só quando ele está definido', async () => {
    const semNada = await escada();
    expect(semNada.tela.achar((n) => n.props['aria-label'] === 'Remover padrao')).toHaveLength(0);
    await limpar();

    const { tela, onResetSegmentoPadrao } = await escada({ segmentoPadraoDefinido: true });
    expect(tela.achar((n) => n.props['aria-label'] === 'Remover padrao')).toHaveLength(1);
    await tela.disparar(rotulado(tela, 'Remover padrao'), 'onClick');
    expect(onResetSegmentoPadrao).toHaveBeenCalledTimes(1);
  });
});
