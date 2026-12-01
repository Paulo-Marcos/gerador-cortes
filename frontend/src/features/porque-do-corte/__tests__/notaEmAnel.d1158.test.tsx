import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Corte } from '@/types/models';
import { ActionBar } from '@/upgrade/ActionBar';
import type { Chrome, ChromeBarra } from '@/upgrade/UpgradeChrome';
import { SeloDaNota } from '../SeloDaNota';

// D-1158 (DIRECAO §7.3): na barra de ação das telas de um corte, a nota da IA é um anel com o
// número e o "Por quê" ao lado, num botão que abre o porquê. O anel diz a nota ao leitor de
// tela ("Nota da IA 21 de 30"), e a barra é a mesma no editor, na Pós e na Revisão.

let publicado: Chrome | null = null;
vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: Chrome) => {
    publicado = chrome;
  },
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({ useProjeto: () => ({ data: undefined }) }));

const { BancadaChrome } = await import('@/features/editor/BancadaChrome');
const { montarBarraDoEditor } = await import('@/features/editor/acoesDoEditor');
const { montarPrimarioDaPos } = await import('@/features/post-production/postProductionNavigation');
const { primarioDaRevisao } = await import('@/features/final-review/primarioDaRevisao');

const SCORE = { hook: 7, flow: 6, value: 8, total: 21 };

/** O `<button>` do selo, do começo ao fim, no HTML de uma tela. */
const botaoDaNota = (html: string) => html.match(/<button[^>]*title="Nota da IA[^"]*"[^>]*>.*?Por quê<\/span><\/button>/s)?.[0];

/**
 * O nome acessível do botão, calculado como o navegador faz neste caso: sem `aria-label` no
 * botão, o nome vem do conteúdo; o anel (`role="img"`) entra pelo próprio `aria-label` e o
 * miolo dele, `aria-hidden`, não conta.
 */
function nomeAcessivel(botao: string) {
  expect(botao.match(/^<button[^>]*>/)![0]).not.toContain('aria-label');
  const semAnel = botao.replace(/<span role="img" aria-label="([^"]*)".*?<\/span><\/span>/s, ' $1 ');
  return semAnel.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
}

describe('SeloDaNota — a nota em anel e o "Por quê"', () => {
  it('o anel diz a nota ao leitor de tela, e o botão se chama pelo que mostra', () => {
    const botao = botaoDaNota(renderToStaticMarkup(<SeloDaNota score={SCORE} onAbrir={vi.fn()} />))!;
    expect(botao).toContain('role="img" aria-label="Nota da IA 21 de 30"');
    expect(nomeAcessivel(botao)).toBe('Nota da IA 21 de 30 Por quê');
  });

  it('desenha a fração da nota no anel e o número no miolo, sem o selo antigo', () => {
    const html = renderToStaticMarkup(<SeloDaNota score={SCORE} onAbrir={vi.fn()} />);
    expect(html).toContain('--p:70');
    expect(html).toMatch(/<span aria-hidden="true"[^>]*><span[^>]*>21<\/span><\/span>/);
    expect(html).not.toContain('>IA 21/30<');
  });

  it('a dica ainda traz as três notas e lembra o W', () => {
    const html = renderToStaticMarkup(<SeloDaNota score={SCORE} onAbrir={vi.fn()} />);
    expect(html).toContain('title="Nota da IA 21/30 (Gancho 7 · Fluxo 6 · Valor 8) — W explica por quê"');
  });

  it.each([
    [26, 'ok'],
    [24, 'ok'],
    [21, 'info'],
    [20, 'info'],
    [19, 'aviso'],
  ])('nota %i: o anel vai na faixa %s', (total, faixa) => {
    expect(renderToStaticMarkup(<SeloDaNota score={{ total }} onAbrir={vi.fn()} />)).toContain(`data-cor="${faixa}"`);
  });

  it('clicar no anel ou no "Por quê" abre o porquê', () => {
    const abrir = vi.fn();
    (SeloDaNota({ score: SCORE, onAbrir: abrir }) as ReactElement<{ onClick: () => void }>).props.onClick();
    expect(abrir).toHaveBeenCalledOnce();
  });

  it('sem nota, nem anel nem "Por quê"', () => {
    expect(renderToStaticMarkup(<SeloDaNota score={undefined} onAbrir={vi.fn()} />)).toBe('');
  });
});

// ── As três telas de um corte ────────────────────────────────────────────────────────────
// Cada uma monta a `BancadaChrome` com a barra que a própria tela passa (EditorPage,
// ScenesPostProductionPage, FinalReviewPage); aqui a barra publicada vai à `ActionBar`.

const CORTE = {
  id: 'c1',
  numero: 1,
  projeto_id: 'p1',
  titulo_proposto: 'O erro do BC',
  status: 'aprovado',
  score: SCORE,
  desvios: [],
  motivo_riscado: [],
} as unknown as Corte;

const BARRA_DO_EDITOR = () =>
  montarBarraDoEditor({
    aprovado: true,
    brutoPronto: true,
    brutoOcupado: false,
    salvando: false,
    onAlternarVeredito: vi.fn(),
    onGerarBruto: vi.fn(),
    onIrParaPos: vi.fn(),
  });

const BARRA_DA_POS = (): Partial<ChromeBarra> => ({
  veredito: { aprovado: true, onAlternar: vi.fn() },
  primario: montarPrimarioDaPos({
    rodando: false,
    progresso: 0,
    videoPronto: false,
    brutoAusente: false,
    arquivosLimpos: false,
    nuncaGerou: true,
    gerandoBruto: false,
    planoValidado: true,
    onRenderizar: vi.fn(),
    onIrAoEditor: vi.fn(),
  }),
});

const BARRA_DA_REVISAO = (): Partial<ChromeBarra> => ({
  veredito: { aprovado: true, onAlternar: vi.fn() },
  terciario: { titulo: 'Metadados do corte — editar aqui', icone: 'tags', onClick: vi.fn() },
  primario: primarioDaRevisao([], vi.fn()),
});

const TELAS = {
  editor: () => ({ barra: BARRA_DO_EDITOR(), onSalvar: vi.fn(), riscar: { onRiscar: vi.fn() }, semLista: true }),
  'Pós': () => ({ barra: BARRA_DA_POS() }),
  'Revisão': () => ({ barra: BARRA_DA_REVISAO() }),
};

function comProvedores(no: React.ReactNode) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <TooltipProvider>{no}</TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function barraDaTela(tela: keyof typeof TELAS) {
  publicado = null;
  comProvedores(
    <BancadaChrome
      projetoId="p1"
      tituloLive="Live"
      cortes={[CORTE]}
      corte={CORTE}
      exportStatus={[]}
      caminhoDoCorte={() => '/'}
      sub=""
      fire={false}
      sujo={false}
      salvando={false}
      brutoPronto
      brutoOcupado={false}
      onToggleFire={vi.fn()}
      onAprovar={vi.fn()}
      {...TELAS[tela]()}
    />,
  );
  return comProvedores(<ActionBar barra={(publicado as Chrome | null)!.barra!} />);
}

describe('a nota em anel nas três telas de um corte', () => {
  it.each(Object.keys(TELAS) as (keyof typeof TELAS)[])('%s: a barra leva um anel da nota e o "Por quê"', (tela) => {
    const html = barraDaTela(tela);
    expect(html.match(/aria-label="Nota da IA 21 de 30"/g)).toHaveLength(1);
    expect(html.match(/>Por quê<\/span><\/button>/g)).toHaveLength(1);
    expect(html).not.toContain('IA 21/30</span>');
    expect(nomeAcessivel(botaoDaNota(html)!)).toBe('Nota da IA 21 de 30 Por quê');
  });

  it('o botão da nota é o mesmo nas três', () => {
    const [editor, pos, revisao] = (Object.keys(TELAS) as (keyof typeof TELAS)[]).map((t) => botaoDaNota(barraDaTela(t)));
    expect(editor).toBeDefined();
    expect(pos).toBe(editor);
    expect(revisao).toBe(editor);
  });
});
