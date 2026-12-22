// Issue 569: a voz também se lê sobre o tingido mais forte que a tela pinta. O `identidadePintada.d1289`
// mede o de 13%; o hover do "Só os no ar" e o item perigoso do menu passam disso, e o verde novo da Ardósia
// caía a 4,4:1 ali. A força do tingido sai do código da tela: subi-la, ou escurecer a voz, reprova.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { contraste, sobre, TEMAS, type Rgb } from './pilhaSobreAurora';

const TINGIDOS = [
  { peca: 'hover do "Só os no ar"', voz: 'ok', fundo: 'painel', arquivo: 'features/projeto-detalhe/SeloNoAr.tsx', forca: /hover:bg-ok\/(\d+)/ },
  { peca: 'item perigoso do menu', voz: 'erro', fundo: 'pop', arquivo: 'components/ui/menu.tsx', forca: /hover:bg-\[color-mix\(in_srgb,var\(--cc-erro\)_(\d+)%/ },
];

describe.each(TINGIDOS)('$peca', ({ voz, fundo, arquivo, forca }) => {
  const achado = forca.exec(readFileSync(resolve(__dirname, '../..', arquivo), 'utf-8'));

  it.each(Object.entries(TEMAS))('lê-se a 4,5:1 (%s)', (_nome, t) => {
    expect(achado, `o tingido em ${arquivo}`).not.toBeNull();
    const cor = (token: string) => t.cor(token).slice(0, 3) as Rgb;
    const tingido = sobre([...cor(voz), Number(achado?.[1]) / 100], cor(fundo));
    expect(contraste(cor(voz), tingido)).toBeGreaterThanOrEqual(4.5);
  });
});
