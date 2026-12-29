import { Thumbnail } from '@remotion/player';
import type { ComponentType, ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { MarcasDoCorte } from '@video-renderer/public-api';
import { COMPONENTES_PADRAO } from '@/shared/palco/palcoLimpo';

// D-1343 (RN-79): o PNG que entra no vídeo sai dos entries do Remotion, e não da
// prévia. Aqui se desenha a composição que cada entry registra.

type Composicao = ReactElement<{ component: ComponentType<Record<string, unknown>>; width: number; height: number; defaultProps: object }>;

const registradas = vi.hoisted(() => [] as (() => unknown)[]);
vi.mock('remotion', async (original) => ({
  ...(await original<typeof import('remotion')>()),
  registerRoot: (raiz: () => unknown) => registradas.push(raiz),
}));

await import('@video-renderer/youtube-bg/palco-entry');
await import('@video-renderer/youtube-bg/palco-short-entry');
const [horizontal, short] = registradas.map((raiz) => (raiz() as Composicao).props);

const png = ({ component, width, height, defaultProps }: Composicao['props'], marcas: MarcasDoCorte, estilo = 'limpo') =>
  renderToStaticMarkup(
    <Thumbnail
      component={component}
      inputProps={{ ...defaultProps, componentes: { ...COMPONENTES_PADRAO, estilo, marcas } }}
      compositionWidth={width}
      compositionHeight={height}
      frameToDisplay={0}
      durationInFrames={1}
      fps={30}
    />,
  );

const FIRE = { fire: true, leitura: false };
const LEITURA = { fire: false, leitura: true };

describe('o PNG do palco sai na cor do corte (D-1343)', () => {
  it.each([
    ['horizontal', horizontal],
    ['short', short],
  ])('%s: as duas luzes', (_nome, composicao) => {
    const fire = png(composicao, FIRE);
    expect(fire).toContain('at 0% 100%, rgba(255,84,44,');
    expect(fire).toContain('at 100% 0%, rgba(255,168,38,');
    expect(png(composicao, LEITURA)).toContain('at 0% 100%, rgba(64,120,255,');
  });

  it('horizontal: o papel da placa', () => {
    expect(png(horizontal, FIRE)).toContain('color:#FF7A45');
    expect(png(horizontal, LEITURA)).toContain('color:#6FB4FF');
  });

  it.each([
    ['horizontal', horizontal],
    ['short', short],
  ])('%s: o estilo atual não muda com as marcas', (_nome, composicao) => {
    expect(png(composicao, FIRE, 'atual')).toBe(png(composicao, LEITURA, 'atual'));
  });
});
