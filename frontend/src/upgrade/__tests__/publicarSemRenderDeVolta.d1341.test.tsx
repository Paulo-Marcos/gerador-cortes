import { afterEach, expect, it } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { UpgradeChromeProvider, useChrome, useDefinirChrome } from '../UpgradeChrome';

// D-1341: publicar o cabeçalho renderizava de volta a própria tela que publicou, porque
// ela assinava o contexto que acabara de mudar. Só quem LÊ a casca precisa disso.

let telas = 0;
let titulos: (string | undefined)[] = [];

function Tela() {
  telas++;
  useDefinirChrome({ titulo: 'Corte #7' }, []);
  return null;
}
function Casca() {
  titulos.push(useChrome().titulo as string | undefined);
  return null;
}

let montagem: ReturnType<typeof montar> | undefined;
afterEach(async () => {
  await montagem?.limpar();
  telas = 0;
  titulos = [];
});

it('a tela que publica renderiza uma vez só, e a casca recebe o título', async () => {
  montagem = montar(
    <UpgradeChromeProvider>
      <Casca />
      <Tela />
    </UpgradeChromeProvider>,
  );
  await assentar();
  expect(titulos.at(-1)).toBe('Corte #7');
  expect(telas).toBe(1);
});
