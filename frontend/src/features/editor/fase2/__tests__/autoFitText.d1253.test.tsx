import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { AutoFitText } from '@video-renderer/cenas-v2/_shared/AutoFitText';

// D-1253: o teste do AutoFitText morava no video-renderer, que não tem
// executor de teste de componente, e nunca rodou. Aqui o vitest do frontend o
// alcança pelo alias. O markup do servidor basta: o que se confere é o que o
// componente desenha, não a medida (o efeito de layout só roda no navegador).

function caixas(markup: string) {
  const [externa, interna] = markup.match(/<div[^>]*>/g) ?? [];
  return { externa: externa ?? '', interna: interna ?? '' };
}

describe('AutoFitText', () => {
  it('renderiza o conteúdo (children)', () => {
    const markup = renderToStaticMarkup(
      <AutoFitText maxHeight={100}>
        <div data-testid="content">Texto Grande</div>
      </AutoFitText>,
    );

    expect(markup).toContain('<div data-testid="content">Texto Grande</div>');
  });

  it('aplica estilos base no container', () => {
    const { externa, interna } = caixas(
      renderToStaticMarkup(
        <AutoFitText maxHeight={200} className="custom-class" style={{ marginTop: 10 }}>
          <div>Conteúdo</div>
        </AutoFitText>,
      ),
    );

    expect(externa).toContain('class="custom-class"');
    expect(externa).toContain('margin-top:10px');
    expect(externa).toContain('height:200px');
    // A caixa de dentro é a que se mede: coluna flexível na largura toda.
    expect(interna).toContain('display:flex');
    expect(interna).toContain('flex-direction:column');
    expect(interna).toContain('width:100%');
  });
});
