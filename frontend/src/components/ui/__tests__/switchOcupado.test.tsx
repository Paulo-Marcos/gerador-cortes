import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { Switch } from '../switch';

// Quem usa `aria-disabled` para manter o foco enquanto grava ou renderiza ignora o toque.
// Sem a aparência de desligado, o interruptor parecia pronto e não respondia.
it('aria-disabled também fica com aparência de desligado', () => {
  const html = renderToStaticMarkup(<Switch checked onCheckedChange={() => undefined} aria-disabled aria-label="x" />);
  const classes = /class="([^"]*)"/.exec(html)![1].replaceAll('&quot;', '"').split(' ');
  const desligado = classes.filter((c) => c.startsWith('disabled:'));

  expect(desligado.length).toBeGreaterThan(0);
  expect(classes).toEqual(expect.arrayContaining(desligado.map((c) => `aria-${c}`)));
});
