// D-1199: as peças compartilhadas declaram a proporção certa, e o atributo não manda no
// tamanho de quem se mede pela própria imagem (a capa ampliada).
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Aurora } from '../aurora';
import { AvatarDoCanal } from '../avatar-do-canal';
import { ImagemAmpliada, ImagemAmpliavel } from '../imagem-ampliavel';
import { Miniatura } from '../miniatura';

const imagem = (html: string) => /<img [^>]*>/.exec(html)?.[0] ?? '';
const semAcao = () => undefined;

describe('proporção declarada nas imagens (D-1199)', () => {
  it('a miniatura deitada é 16:9 e a do short, 9:16', () => {
    expect(imagem(renderToStaticMarkup(<Miniatura src="/a.jpg" />))).toContain(
      'width="1280" height="720"',
    );
    expect(imagem(renderToStaticMarkup(<Miniatura src="/a.jpg" proporcao="9/16" />))).toContain(
      'width="1080" height="1920"',
    );
  });

  it('o avatar é quadrado, no tamanho pedido, e carrega quando aparece', () => {
    const img = imagem(
      renderToStaticMarkup(<AvatarDoCanal nome="Canal" imagem="/a.jpg" tamanho={28} />),
    );
    expect(img).toContain('width="28" height="28"');
    expect(img).toContain('loading="lazy"');
  });

  it('a aurora é a miniatura de 64 px em 16:9 e carrega quando aparece', () => {
    const img = imagem(renderToStaticMarkup(<Aurora src="blob:capa" />));
    expect(img).toContain('width="64" height="36"');
    expect(img).toContain('loading="lazy"');
  });

  it('a ampliável é 16:9 por padrão e aceita a proporção de quem chama', () => {
    expect(imagem(renderToStaticMarkup(<ImagemAmpliavel src="/a.jpg" alt="Capa" />))).toContain(
      'width="1280" height="720"',
    );
    expect(
      imagem(
        renderToStaticMarkup(
          <ImagemAmpliavel src="/a.jpg" alt="Capa" width={1080} height={1920} />,
        ),
      ),
    ).toContain('width="1080" height="1920"');
  });

  it('ampliada, o CSS anula o tamanho do atributo: a imagem segue no tamanho dela', () => {
    const img = imagem(
      renderToStaticMarkup(
        <ImagemAmpliada src="/a.jpg" alt="Capa" width={1080} height={1920} onFechar={semAcao} />,
      ),
    );
    expect(img).toContain('width="1080" height="1920"');
    expect(img).toMatch(/class="[^"]*\bh-auto\b[^"]*\bw-auto\b/);
  });
});
