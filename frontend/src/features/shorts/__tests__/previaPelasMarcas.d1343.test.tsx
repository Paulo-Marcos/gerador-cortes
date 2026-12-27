import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { COMPONENTES_PADRAO, type ComponentesDoPalco } from '@/shared/palco/palcoLimpo';
import { PalcoPrevia } from '../PalcoPrevia';
import type { PlanoDesenhavel } from '../shortsApi';

// D-1343 (RN-79): a prévia do short pinta o fundo com as marcas do corte em foco.

const palco = vi.hoisted(() => ({ atual: {} as unknown }));
vi.mock('@/features/channels/useChannels', () => ({ usePalcoParaPrevia: () => palco.atual }));

const plano = {
  canvas: { largura: 1080, altura: 1920 },
  moldura: 'palco',
  fundo: '#000',
  fundo_editorial: '',
  recortes: [],
} as unknown as PlanoDesenhavel;

function previa(marcas: ComponentesDoPalco['marcas']): string {
  palco.atual = { ...COMPONENTES_PADRAO, estilo: 'limpo', marcas };
  return renderToStaticMarkup(<PalcoPrevia plano={plano} video={{ current: null }} />);
}

it('a prévia do short sai na cor do corte', () => {
  const fire = previa({ fire: true, leitura: false });
  expect(fire).toContain('at 0% 100%, rgba(255,84,44,');
  expect(fire).toContain('at 100% 0%, rgba(255,168,38,');
  expect(previa({ fire: false, leitura: true })).toContain('at 0% 100%, rgba(64,120,255,');
});
