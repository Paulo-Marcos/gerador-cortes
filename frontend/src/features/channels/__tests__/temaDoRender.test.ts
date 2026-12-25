import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';

const fonte = (arquivo: string) => readFileSync(resolve(__dirname, '..', arquivo), 'utf8');

it('o cartão do tema tem o nome que o índice das Configurações dá a ele', () => {
  const noIndice = /id: 'tema-do-render', rotulo: '([^']+)'/.exec(fonte('ChannelsPage.tsx'))?.[1];
  const noCartao = /<h2[^>]*>([^<]+)<\/h2>/.exec(fonte('ChannelThemeSection.tsx'))?.[1];
  expect(noIndice).toBe('Tema do render');
  expect(noCartao).toBe(noIndice);
});
