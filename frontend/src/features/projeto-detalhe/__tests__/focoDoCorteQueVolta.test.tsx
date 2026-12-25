import { createElement } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { focarALinhaQueVolta, useFocoDaLinhaNaUrl } from '../useFocoDaLinhaNaUrl';

// Com o riscado fora da lista, o Desfazer age numa linha que já saiu da página: a nova só
// nasce quando a lista recarrega. O foco precisa chegar a ela, sem tirar o de quem digita.

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

const elemento = (isConnected: boolean) =>
  ({ isConnected, focus: vi.fn(), scrollIntoView: vi.fn() }) as unknown as HTMLElement;

/** Monta a linha do corte com o hook de verdade; `antes` roda com o documento já no lugar. */
async function montarLinha(corteId: string, antes: () => void) {
  const nova = elemento(true);
  function Linha() {
    const ref = useFocoDaLinhaNaUrl(corteId);
    ref.current = nova;
    return null;
  }
  ({ limpar } = montar(createElement(MemoryRouter, null, createElement(Linha))));
  Object.assign(document, { body: {}, getElementById: () => null });
  antes();
  await assentar();
  return nova;
}

describe('o foco no corte que o Desfazer trouxe de volta', () => {
  it('a linha antiga saiu: a nova toma o foco quando aparece, uma vez só', async () => {
    const antiga = elemento(false);
    const nova = await montarLinha('c1', () => focarALinhaQueVolta('c1', antiga));
    expect(nova.focus).toHaveBeenCalledOnce();
    expect(antiga.focus).not.toHaveBeenCalled();
    await limpar();

    const depois = await montarLinha('c1', () => undefined);
    expect(depois.focus).not.toHaveBeenCalled();
  });

  it('outra linha que nasce antes não gasta o recado nem pega o foco', async () => {
    const outra = await montarLinha('c2', () => focarALinhaQueVolta('c1', elemento(false)));
    expect(outra.focus).not.toHaveBeenCalled();
    await limpar();
    const nova = await montarLinha('c1', () => undefined);
    expect(nova.focus).toHaveBeenCalledOnce();
  });

  it('quem já está digitando na busca não perde o foco', async () => {
    const nova = await montarLinha('c1', () => {
      Object.assign(document, { activeElement: { tagName: 'INPUT' } });
      focarALinhaQueVolta('c1', elemento(false));
    });
    expect(nova.focus).not.toHaveBeenCalled();
  });

  it('riscados à vista: a linha segue na página e recebe o foco na hora', async () => {
    const naPagina = elemento(true);
    const nova = await montarLinha('c1', () => focarALinhaQueVolta('c1', naPagina));
    expect(naPagina.focus).toHaveBeenCalledOnce();
    expect(nova.focus).not.toHaveBeenCalled();
  });
});
