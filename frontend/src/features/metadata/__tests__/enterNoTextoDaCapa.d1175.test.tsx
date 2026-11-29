import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Corte } from '@/types/models';
import { TextosDoCorte } from '../TextosDoCorte';
import type { EstadoDoCard } from '../useMetadataCard';

// D-1175: texto de capa é uma linha, então o Enter sai do campo (e sair salva) em vez de
// quebrar a linha; o Shift+Enter segue quebrando. `renderToStaticMarkup` não enxerga
// manipulador de tecla, por isso aqui a tela é montada e a tecla é apertada.

const save = vi.fn();
let tela: ReturnType<typeof montarComElementos> | undefined;

afterEach(async () => {
  await tela?.limpar();
  save.mockReset();
});

async function apertarNoTextoDaCapa(tecla: { key: string; shiftKey?: boolean }) {
  const card = {
    title: 'Um título',
    coverText: 'CAPA NOVA',
    description: '',
    tagsText: '',
    showDescription: false,
    showTitleSuggestions: false,
    showThumbSuggestions: false,
    titleSuggestions: [],
    thumbSuggestions: [],
    rotuloIa: 'Regerar metadados',
    metadadosEmVoo: null,
    save,
  } as unknown as EstadoDoCard;
  tela = montarComElementos(
    <TooltipProvider>
      <TextosDoCorte card={card} cut={{ id: 'c1', numero: 1 } as unknown as Corte} />
    </TooltipProvider>,
  );
  await assentar();
  const [campo] = tela.achar((no) => no.props.name === 'texto_capa');
  const preventDefault = vi.fn();
  // Como no navegador: sair do campo dispara o `onBlur` dele.
  const blur = vi.fn(() => (campo.props.onBlur as () => void)());
  await tela.disparar(campo, 'onKeyDown', { shiftKey: false, ...tecla, preventDefault, currentTarget: { blur } });
  return { preventDefault, blur };
}

describe('D-1175 · o Enter no "Texto da capa"', () => {
  it('sai do campo e salva o texto, sem quebrar a linha', async () => {
    const { preventDefault, blur } = await apertarNoTextoDaCapa({ key: 'Enter' });
    expect(preventDefault).toHaveBeenCalledTimes(1);
    expect(blur).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledExactlyOnceWith({ texto_capa: 'CAPA NOVA' });
  });

  it.each([
    ['o Shift+Enter', { key: 'Enter', shiftKey: true }],
    ['uma letra', { key: 'a' }],
  ])('%s segue no campo: não sai nem salva', async (_, tecla) => {
    const { preventDefault, blur } = await apertarNoTextoDaCapa(tecla);
    expect(preventDefault).not.toHaveBeenCalled();
    expect(blur).not.toHaveBeenCalled();
    expect(save).not.toHaveBeenCalled();
  });
});
