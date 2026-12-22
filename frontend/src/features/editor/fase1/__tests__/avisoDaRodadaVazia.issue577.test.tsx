import { isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { ProviderIA } from '@/lib/providerIa';
import { conteudoDaAbaDecisoes, type AcoesDasDecisoes } from '../AbaDasDecisoes';
import { AvisoDaRodadaVazia } from '../AvisoDaRodadaVazia';

// Issue #577 (RN-50): a rodada de trechos vazia avisa e oferece o outro provedor. Sem DOM:
// o HTML sai do renderToStaticMarkup, e o clique, do onClick do botão na árvore.

const gerarTrechosIA = vi.fn();
const nada = () => {};

beforeEach(() => gerarTrechosIA.mockClear());

function acoes(emVoo?: ProviderIA): AcoesDasDecisoes {
  return {
    irPara: nada,
    adicionarNoCursor: nada,
    riscar: nada,
    restaurar: nada,
    desfazerRodada: nada,
    voltarABordaDaIa: nada,
    decidirOsSilencios: nada,
    gerarManual: nada,
    gerarTrechosIA,
    pendente: { claude: { isPending: Boolean(emVoo), provider: emVoo } },
  } as unknown as AcoesDasDecisoes;
}

/** A aba Decisões inteira, com o corte como a API o devolve. */
function aba(provedores?: ProviderIA[]) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <TooltipProvider>
          {conteudoDaAbaDecisoes({
            corteId: 'c1',
            desvios: [],
            selectedDesvioIdx: null,
            transcricao: [],
            corte: { desvios_riscados: [], trechos_da_ultima_rodada: 0, provedores_sem_trechos: provedores ?? [] },
            janela: { inicio_seg: 0, fim_seg: 900 },
            acoes: acoes(),
          })}
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

type Elemento = ReactElement<{ children?: ReactNode; onClick?: () => void; disabled?: boolean }>;
function elementos(no: ReactNode): Elemento[] {
  if (Array.isArray(no)) return no.flatMap(elementos);
  if (!isValidElement(no)) return [];
  const el = no as Elemento;
  return [el, ...elementos(el.props.children)];
}
const botaoDaOferta = (semTrechos: ProviderIA[], gerando = false) =>
  elementos(AvisoDaRodadaVazia({ semTrechos, gerando, onGerar: gerarTrechosIA })).find((el) => el.props.onClick);

describe('aviso da rodada de trechos vazia (#577)', () => {
  it('a aba Decisões avisa que a IA não achou e oferece o outro provedor', () => {
    const html = aba(['gemini']);

    expect(html).toContain('A IA não achou trechos');
    expect(html).toContain('A última rodada, com o Gemini, voltou vazia.');
    expect(html).toContain('Gerar com o Claude');
    expect(html).not.toContain('Gerar com o Gemini');
    // O vazio de sempre mandaria usar a IA que acabou de voltar vazia.
    expect(html).not.toContain('Nenhum trecho marcado');
  });

  it('sem rodada vazia, a aba fica como era', () => {
    const html = aba();

    expect(html).not.toContain('A IA não achou trechos');
    expect(html).toContain('Nenhum trecho marcado');
  });

  it('só o clique roda, e com o provedor que ainda não tentou', () => {
    aba(['gemini']);
    expect(gerarTrechosIA).not.toHaveBeenCalled();

    botaoDaOferta(['gemini'])?.props.onClick?.();
    botaoDaOferta(['claude'])?.props.onClick?.();
    expect(gerarTrechosIA.mock.calls).toEqual([['claude'], ['gemini']]);
  });

  it('com os dois vazios, diz isso e não oferece rodada', () => {
    const html = aba(['claude', 'gemini']);

    expect(html).toContain('O Claude e o Gemini voltaram vazios');
    expect(html).not.toContain('Gerar com o');
  });

  it('com uma geração em voo, a oferta espera', () => {
    expect(botaoDaOferta(['gemini'], true)?.props.disabled).toBe(true);
    expect(botaoDaOferta(['gemini'])?.props.disabled).toBe(false);
  });
});
