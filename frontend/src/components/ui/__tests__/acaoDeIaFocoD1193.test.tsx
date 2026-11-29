import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { AcaoDeIa } from '../acao-de-ia';

// D-1193: o que o `data-sala` representava nos testes antigos é "o controle desenha o próprio
// foco". A AcaoDeIa não tinha essa prova fora do teste de marcador.
const noop = () => {};

describe('AcaoDeIa da Sala sem o marcador (D-1193)', () => {
  it('todos os botões desenham o próprio anel de foco', () => {
    const html = renderToStaticMarkup(
      <AcaoDeIa rotulo="Gerar" emVoo={null} onGerar={noop} aparencia="sala-escura" asDuas={{ onGerar: noop, emVoo: false }} />,
    );
    const botoes = html.match(/<button[^>]*>/g) ?? [];
    expect(botoes.length).toBeGreaterThanOrEqual(3);
    for (const botao of botoes) expect(botao).toMatch(/focus-visible:(outline|ring)-foco/);
  });
});
