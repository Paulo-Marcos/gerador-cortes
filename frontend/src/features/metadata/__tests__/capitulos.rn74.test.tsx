import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { metadataKey, statusBrutoKey } from '@/shared/chavesDeCache';
import type { Corte } from '@/types/models';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { AvisosDoEnvio } from '@/features/projeto-detalhe/AvisosDoEnvio';
import { TextosDoCorte } from '../TextosDoCorte';
import type { EstadoDoCard } from '../useMetadataCard';

// RN-74: os capítulos seguem o bruto, e a tela diz quando o YouTube os recusaria.

vi.mock('@/features/editor/api/bruto', () => ({
  brutoApi: { statusClipBruto: vi.fn(async () => ({ corte_id: 'c1', status: 'pronto' })) },
}));
const { buscarStatusBruto } = await import('@/features/editor/useBruto');

const desenhar = (avisos: string[]) => {
  const card = {
    title: 'T', coverText: '', description: '00:00 A', tagsText: '', titleSuggestions: [], thumbSuggestions: [],
    showDescription: false, rotuloIa: 'Regerar', metadadosEmVoo: null, save: vi.fn(), setTitle: vi.fn(),
    generateMetadataClaude: { mutate: vi.fn() }, meta: { avisos_dos_capitulos: avisos },
  } as unknown as EstadoDoCard;
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider><TextosDoCorte card={card} cut={{ id: 'c1' } as Corte} /></ToastProvider>
    </QueryClientProvider>,
  );
};

it('diz por que o YouTube não mostraria os capítulos, mesmo com o bloco fechado', () => {
  expect(desenhar(['são 1, e o YouTube pede ao menos 3'])).toContain(
    'O YouTube não vai mostrar os capítulos: são 1, e o YouTube pede ao menos 3.',
  );
  expect(desenhar([])).not.toContain('não vai mostrar os capítulos');
});

it('antes de publicar, diz de qual corte é o aviso, e cala nos outros', () => {
  const corte = (numero: number, avisos_do_envio: string[]) =>
    statusExportPendente({ corte_id: `c${numero}`, numero, titulo: 'T', avisos_do_envio });
  const html = renderToStaticMarkup(
    <AvisosDoEnvio cortes={[corte(1, []), corte(2, ['capítulos: estão fora de ordem'])]} />,
  );
  expect(html).toContain('Corte #2, capítulos: estão fora de ordem.');
  expect(html).not.toContain('Corte #1');
  expect(renderToStaticMarkup(<AvisosDoEnvio cortes={[corte(1, [])]} />)).toBe('');
});

it.each([['cortando', true], ['pronto', false]])('bruto que estava %s: relê a descrição = %s', async (antes, rele) => {
  const qc = new QueryClient();
  qc.setQueryData(statusBrutoKey('c1'), { corte_id: 'c1', status: antes });
  qc.setQueryData(metadataKey('c1'), {});
  await buscarStatusBruto(qc, 'c1');
  expect(qc.getQueryState(metadataKey('c1'))?.isInvalidated).toBe(rele);
});
