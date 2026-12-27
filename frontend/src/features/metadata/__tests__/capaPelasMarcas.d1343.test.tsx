import { Thumbnail } from '@remotion/player';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { ALTURA_DA_CAPA, CapaTikTok, LARGURA_DA_CAPA, type CapaTikTokProps } from '@video-renderer/public-api';
import { propsDaPrevia, type PainelDaCapa } from '../estiloDaCapa';

// D-1343: a capa do TikTok no estilo limpo sai na cor do vídeo do corte.

const faixa = { x: 50, y: 300, w: 980, h: 100 };
const painel = (estilo: string) =>
  ({
    efetivo: {
      estilo,
      fundo: 'aurora',
      visiveis: { etiqueta: true, arte: true, selo: true, cabecalho: false, acento: true },
      faixas: { etiqueta: faixa, arte: faixa, selo: faixa, cabecalho: faixa, acento: faixa },
    },
    fundo_do_atual: 'hud-forte',
    cabecalho: { nome: 'Canal', handle: '@canal', imagem: '' },
  }) as unknown as PainelDaCapa;

const capa = (estilo: string, marcas?: CapaTikTokProps['marcas']) =>
  renderToStaticMarkup(
    <Thumbnail
      component={CapaTikTok}
      inputProps={propsDaPrevia(painel(estilo), 'juro', '', marcas)}
      compositionWidth={LARGURA_DA_CAPA}
      compositionHeight={ALTURA_DA_CAPA}
      frameToDisplay={0}
      durationInFrames={1}
      fps={30}
    />,
  );

it('a capa limpa leva a luz, o selo e o traço na cor do corte', () => {
  const fire = capa('limpo', { fire: true, leitura: false });
  expect(fire).toContain('rgba(255,84,44,');
  expect(fire.match(/#FF7A45/g)).toHaveLength(2);
  expect(capa('limpo')).toContain('#45D6A0');
});

it('a capa no estilo atual não muda com as marcas', () => {
  expect(capa('atual', { fire: true, leitura: false })).toBe(capa('atual'));
});
