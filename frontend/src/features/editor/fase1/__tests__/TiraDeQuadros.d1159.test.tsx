import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { Desvio } from '@/types/models';
import { TiraDeQuadros } from '../TiraDeQuadros';
import type { VistaDaOnda } from '../posicoesDaFaixa';

// D-1159 (DIRECAO §7.3): a filmstrip acima da onda, com o véu do que sai por cima dela
// também. O desenho da tira; as posições vêm da conta pura (posicoesDaFaixa.ts).

const VISTA: VistaDaOnda = { rolagem: 0, larguraVisivel: 300, larguraTotal: 2400, duracao: 120 };
const PLANO = {
  offset_sec: 90,
  passo_seg: 2,
  quantidade: 60,
  largura_quadro: 160,
  altura_quadro: 90,
};
const TRECHO: Desvio = { inicio_hms: '00:01:40', fim_hms: '00:01:50', motivo: 'silêncio', origem: 'ia' };

function tira(props: Partial<Parameters<typeof TiraDeQuadros>[0]> = {}) {
  return renderToStaticMarkup(
    <TiraDeQuadros
      estado="pronta"
      plano={PLANO}
      imagemUrl="http://api.test/api/cortes/c1/faixa-de-quadros/0123456789.jpg"
      vista={VISTA}
      audioOffsetSec={90}
      desvios={[]}
      sobAgulha={-1}
      onSeek={() => undefined}
      {...props}
    />,
  );
}

describe('TiraDeQuadros', () => {
  it('desenha os quadros do sprite lado a lado, na altura da tira', () => {
    const html = tira();

    // 40 px de altura em 16:9 = 71,1 px por quadro; 300 px visíveis pedem 5 quadros.
    expect(html.match(/data-quadro=/g)).toHaveLength(5);
    expect(html).toContain('--sprite:url(&quot;http://api.test/api/cortes/c1/faixa-de-quadros/0123456789.jpg&quot;)');
    expect(html).toContain('bg-[image:var(--sprite)]');
  });

  it('cada quadro recorta o seu pedaço do sprite', () => {
    const html = tira();

    // O primeiro quadro cobre 0 a 3,6 s; o meio, 1,8 s, é o quadro 1 do sprite.
    expect(html).toMatch(/data-quadro="1"[^>]*--pos:-71\.1\d*px 0/);
  });

  it('o véu do trecho que sai cobre a tira, com a borda de quem marcou', () => {
    const html = tira({ desvios: [TRECHO] });

    expect(html).toContain('data-trecho="ia"');
    expect(html).toContain('--veu:linear-gradient(color-mix(in oklab, var(--cc-veu) 50%, transparent), color-mix(in oklab, var(--cc-veu) 50%, transparent))');
    expect(html).toContain('--borda:1px solid var(--cc-fio-campo)');
    expect(html).toContain('--x:200px');
    expect(html).toContain('--w:200px');
  });

  it('o trecho sob a agulha ganha o contorno de aviso, como na onda', () => {
    const html = tira({ desvios: [TRECHO], sobAgulha: 0 });

    expect(html).toContain('data-sob-agulha="true"');
    expect(html).toContain('outline-aviso');
  });

  it('carregando: diz que os quadros estão vindo, e a tira mantém a altura', () => {
    const html = tira({ estado: 'carregando', plano: undefined, imagemUrl: undefined });

    expect(html).toContain('carregando quadros…');
    expect(html).toContain('h-10');
    expect(html).not.toContain('data-quadro=');
  });

  it('erro: a tira diz que não há quadros e o véu continua lá', () => {
    const html = tira({ estado: 'erro', plano: undefined, imagemUrl: undefined, desvios: [TRECHO] });

    expect(html).toContain('quadros indisponíveis');
    expect(html).toContain('data-trecho="ia"');
  });

  it('a aparência vai por variável CSS, não por style (DIRECAO §9.3)', () => {
    const html = tira({ desvios: [TRECHO] });
    const estilos = [...html.matchAll(/style="([^"]*)"/g)].map((m) => m[1].replaceAll('&quot;', '"'));

    for (const estilo of estilos) {
      for (const declaracao of estilo.split(';').filter(Boolean)) {
        expect(declaracao.trim().startsWith('--')).toBe(true);
      }
    }
  });
});
