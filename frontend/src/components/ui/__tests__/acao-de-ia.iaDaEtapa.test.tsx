import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { ContextoDasIas, type IasPorEtapa } from '@/lib/iaPorEtapa';
import { AcaoDeIa } from '../acao-de-ia';

// RN-89: o botão destaca a IA que o canal escolheu para a etapa; a outra continua ali.

const render = (ias: IasPorEtapa, props: Partial<Parameters<typeof AcaoDeIa>[0]> = {}) =>
  renderToStaticMarkup(
    <ContextoDasIas.Provider value={ias}>
      <AcaoDeIa rotulo="Gerar cenas" emVoo={null} onGerar={vi.fn()} etapa="cenas" {...props} />
    </ContextoDasIas.Provider>,
  );

const destacados = (html: string) =>
  (html.match(/<button[^>]*>/g) ?? [])
    .filter((b) => b.includes('escolhida para esta etapa'))
    .map((b) => /aria-label="([^"]*)"/.exec(b)?.[1]);

const NO_GEMINI: IasPorEtapa = { cenas: { valor: 'gemini', ia: 'gemini' } };
const DUAS: IasPorEtapa = { analise: { valor: 'as_duas', ia: 'claude' } };

describe('AcaoDeIa com a IA da etapa', () => {
  it('destaca a escolhida e deixa as duas clicáveis', () => {
    const html = render(NO_GEMINI);
    expect(destacados(html)).toEqual(['Gerar cenas com o Gemini']);
    expect(html).toContain('aria-label="Gerar cenas com o Claude"');
    expect(html).not.toContain('disabled=""');
  });

  it('o destaque se vê: só o botão da escolhida tem o fio e o fundo', () => {
    const acesos = (render(NO_GEMINI).match(/<button[^>]*>/g) ?? []).filter((b) => b.includes('var(--cc-iris)'));
    expect(acesos).toHaveLength(1);
    expect(acesos[0]).toContain('aria-label="Gerar cenas com o Gemini"');
  });

  it('sem a configuração lida, não destaca um palpite', () => {
    expect(destacados(render({}))).toEqual([]);
  });

  it('quem não diz a etapa não ganha destaque', () => {
    expect(destacados(render(NO_GEMINI, { etapa: undefined }))).toEqual([]);
  });

  it('com as duas escolhidas, o destaque é do botão "As duas"', () => {
    const html = render(DUAS, {
      rotulo: 'Analisar',
      etapa: 'analise',
      asDuas: { onGerar: vi.fn(), emVoo: false },
    });
    expect(destacados(html)).toEqual(['Analisar com o Claude e o Gemini']);
  });
});
