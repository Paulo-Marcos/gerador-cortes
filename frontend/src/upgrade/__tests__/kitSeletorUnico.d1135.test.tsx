// D-1135: a página Kit tem UM seletor de tema. Antes, Estado, Flutua e Luz gravavam cada
// uma o `data-theme` do <html> e repunham o que acharam ao sair; desmontando em sequência,
// a 2ª e a 3ª repunham o escuro da 1ª, e quem usa o Claro saía do Kit com a tela escura.

import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { KitLuz } from '../kit/KitLuz';
import UpgradeKitPage from '../UpgradeKitPage';

const desenhar = (no: React.ReactNode) =>
  renderToStaticMarkup(
    <ToastProvider>
      <TooltipProvider>{no}</TooltipProvider>
    </ToastProvider>,
  );

const fontesDoKit = [
  'src/upgrade/UpgradeKitPage.tsx',
  'src/upgrade/KitScreen.tsx',
  ...readdirSync('src/upgrade/kit')
    .filter((nome) => nome.endsWith('.tsx'))
    .map((nome) => `src/upgrade/kit/${nome}`),
];

describe('Kit com um seletor de tema só (D-1135)', () => {
  const html = desenhar(<UpgradeKitPage />);

  it('a página mostra um seletor de tema, no cabeçalho', () => {
    expect(html.match(/aria-label="Tema d[^"]*"/g)).toEqual(['aria-label="Tema do kit"']);
    expect(html.slice(0, html.indexOf('<main'))).toContain('aria-label="Tema do kit"');
  });

  it('só a página põe o tema no <html>, e uma vez: as seções mudam juntas', () => {
    const chamadas = fontesDoKit.flatMap((caminho) =>
      (readFileSync(caminho, 'utf8').match(/(?<!function )aplicarTemaNoDocumento\(/g) ?? []).map(() => caminho),
    );
    expect(chamadas).toEqual(['src/upgrade/UpgradeKitPage.tsx']);
  });

  it('a seção Luz, que calcula cor no código, segue o tema que recebe', () => {
    expect(desenhar(<KitLuz tema="light" />)).not.toBe(desenhar(<KitLuz tema="dark" />));
  });

  it('o reexport useUpgradeTheme não volta', () => {
    expect(existsSync('src/upgrade/useUpgradeTheme.ts')).toBe(false);
  });
});
