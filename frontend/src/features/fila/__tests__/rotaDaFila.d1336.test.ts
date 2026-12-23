import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// Sem isto, a rota voltar a carregar a `FilaPage` passaria calada: a prop é opcional.
describe('D-1336 · a rota /fila', () => {
  it('carrega a tela que consulta as pendências', () => {
    const rotas = readFileSync(resolve(__dirname, '../../../routes.tsx'), 'utf-8');
    expect(rotas).toContain("const FilaPage = lazy(() => import('@/features/fila/FilaComPendencias'));");
    expect(rotas).toContain("{ path: 'fila', element: <FilaPage /> }");
  });
});
