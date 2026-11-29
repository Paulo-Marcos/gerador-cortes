import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { TrechosList } from '@/features/editor/fase1/TrechosList';
import type { Desvio } from '@/types/models';
import { AmostrasDeFonte } from '../AmostrasDeFonte';
import { CabecalhoDoFire } from '../CabecalhoDoFire';
import { CandidatoCard } from '../CandidatoCard';
import { CapaModal } from '../CapaModal';
import type { ShortSugerido } from '../shortsApi';

// D-1216 (DIRECAO §3.2): tudo que se aperta é pílula, e a forma vem do componente (§9).
// A D-1194 tinha deixado estes botões e segmented com o raio de campo ou de etiqueta.

const RAIO_DE_CAIXA = /rounded-(campo|etiqueta|ladrilho)/;
const nada = () => undefined;

function html(tela: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } });
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter>{tela}</MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

// Junta os nós de texto; apagar tags com `replace` o CodeQL acusa como saneamento.
const textoDe = (marcacao: string) => [...marcacao.matchAll(/>([^<]+)</g)].map((m) => m[1]).join('');

const botoes = (marcacao: string) => marcacao.match(/<button\b[\s\S]*?<\/button>/g) ?? [];

function botao(marcacao: string, trecho: string) {
  const achado = botoes(marcacao).find((b) => b.includes(trecho));
  if (!achado) throw new Error(`não achei o botão com "${trecho}"`);
  return achado.slice(0, achado.indexOf('>') + 1);
}

function esperarPilula(abertura: string, variante?: string) {
  expect(abertura).toContain('rounded-pilula');
  expect(abertura).not.toMatch(RAIO_DE_CAIXA);
  if (variante) expect(abertura).toContain(`data-variant="${variante}"`);
}

describe('lista de trechos: os botões do pé e da rodada', () => {
  const desvio = {
    inicio_hms: '00:00:14.000',
    fim_hms: '00:00:18.000',
    motivo: 'Repete a tese',
    categoria: 'repeticao',
    origem: 'claude',
  } as unknown as Desvio;
  const lista = () =>
    html(
      <TrechosList
        desvios={[desvio]}
        selectedDesvioIdx={null}
        onSeek={nada}
        onAdicionarTrechoNoCursor={nada}
        onRemoverDesvio={nada}
        onGerarManual={nada}
        onGerarTrechosIA={nada}
        pending={{}}
        trechosDaUltimaRodada={1}
        onDesfazerRodada={nada}
      />,
    );

  it('"Trecho no cursor" é o Button secundário', () => {
    esperarPilula(botao(lista(), 'Trecho no cursor'), 'secundario');
  });

  it('importar à mão é o IconButton de vidro, com o nome para o leitor de tela', () => {
    const abertura = botao(lista(), 'aria-label="Importar trechos manualmente"');
    esperarPilula(abertura, 'vidro');
    expect(abertura).toContain('type="button"');
  });

  it('"Desfazer rodada" é o Button secundário', () => {
    esperarPilula(botao(lista(), 'Desfazer rodada'), 'secundario');
  });
});

describe('cabeçalho do Fire: os clusters', () => {
  const cabecalho = (emVelocidadeNormal = true) =>
    html(
      <CabecalhoDoFire
        {...({
          fire: undefined,
          edicao: { podeDesfazer: false, podeRefazer: false, desfazer: nada, refazer: nada },
          temPalco: true,
          verPalco: true,
          onAlternarPalco: nada,
          fonteDaTranscricao: 'asr_local',
          temPalavras: true,
          legendaVisivel: false,
          onAlternarLegenda: nada,
          velocidade: emVelocidadeNormal ? 1 : 1.5,
          emVelocidadeNormal,
          onAlternarVelocidade: nada,
          finalizado: false,
        } as unknown as Parameters<typeof CabecalhoDoFire>[0])}
      />,
    );

  it.each(['Palco', 'Legenda', 'Desfazer', 'Refazer'])('"%s" é o Button fantasma', (rotulo) => {
    esperarPilula(botao(cabecalho(), `aria-label="${rotulo}"`), 'fantasma');
  });

  it('o ligado continua dito por aria-pressed', () => {
    expect(botao(cabecalho(), 'aria-label="Palco"')).toContain('aria-pressed="true"');
    expect(botao(cabecalho(), 'aria-label="Legenda"')).toContain('aria-pressed="false"');
  });

  it('desfazer sem o que desfazer fica desabilitado e só com o ícone, redondo', () => {
    const abertura = botao(cabecalho(), 'aria-label="Desfazer"');
    expect(abertura).toContain('disabled=""');
    expect(abertura).toContain('aspect-square');
  });

  it('a velocidade é o Button fantasma e só se tinge fora do 1×', () => {
    const normal = botao(cabecalho(true), 'Alternar entre 1x');
    esperarPilula(normal, 'fantasma');
    expect(normal).not.toContain(' bg-iris-suave');
    expect(botao(cabecalho(false), 'Alternar entre 1x')).toContain(' bg-iris-suave');
  });

  it('o trilho de cada cluster acompanha os botões: pílula', () => {
    const trilhos = cabecalho().match(/<div class="[^"]*bg-poco p-0\.5">/g) ?? [];
    expect(trilhos).toHaveLength(2);
    for (const trilho of trilhos) esperarPilula(trilho);
  });
});

describe('capa do short: as abas de origem', () => {
  const modal = () => html(<CapaModal open onClose={nada} short={{ id: 's1', titulo: 'T' }} />);

  it('são o Segmented da Sala, nomeado, com a arte escolhida e na frente', () => {
    const marcacao = modal();
    expect(marcacao).toMatch(/role="(radiogroup|group)"[^>]*aria-label="Origem da capa"/);
    const abas = botoes(marcacao).filter((b) => b.includes('role="radio"'));
    expect(abas.map(textoDe)).toEqual(['Arte desenhada', 'Quadro do vídeo']);
    expect(abas.map((b) => /aria-checked="(true|false)"/.exec(b)?.[1])).toEqual(['true', 'false']);
    for (const aba of abas) esperarPilula(aba.slice(0, aba.indexOf('>') + 1));
  });

  it('cada aba continua explicando a origem no title', () => {
    const marcacao = modal();
    expect(botao(marcacao, 'Arte desenhada')).toContain('title="gere com a IA ou suba a imagem"');
    expect(botao(marcacao, 'Quadro do vídeo')).toContain('title="escolha um instante do short"');
  });
});

// Onde o Button não serve (a amostra veste a própria fonte e a seleção de cada modal;
// o gancho é uma linha de texto da largura do cartão), vale a pílula no elemento.
describe('os dois que seguem crus', () => {
  it('cada amostra de fonte é pílula', () => {
    const amostras = botoes(
      html(<AmostrasDeFonte valor="Anton" onEscolher={nada} rotulo="Fonte" classeDaEscolhida="ESCOLHIDA" />),
    );
    expect(amostras.length).toBeGreaterThan(1);
    for (const amostra of amostras) esperarPilula(amostra);
  });

  it.each(['', 'o juro corre contra você'])('a linha do gancho no cartão é pílula (texto "%s")', (gancho_tela) => {
    const short = {
      id: 's1',
      numero: 1,
      titulo: 'Short',
      status: 'aprovado',
      inicio_seg: 0,
      fim_seg: 30,
      duracao_seg: 30,
      score: 8,
      origem: 'claude',
      segmentos: [],
      cenas: [],
      gancho_tela,
    } as unknown as ShortSugerido;
    const cartao = html(
      <CandidatoCard
        {...({
          short,
          corteId: 'c1',
          emFoco: true,
          ocupado: false,
          aberto: false,
          tempoAtualSeg: 0,
          duracaoBrutoSeg: 60,
        } as unknown as Parameters<typeof CandidatoCard>[0])}
      />,
    );
    esperarPilula(botao(cartao, 'Escrever o gancho que aparece'));
  });
});
