import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Corte } from '@/types/models';
import { TextosDoCorte } from '../TextosDoCorte';
import type { EstadoDoCard } from '../useMetadataCard';

// RN-74: no lugar do aviso sem saída, o app acerta os capítulos ou oferece refazer.

const desenhar = (
  meta: Record<string, unknown>,
  { aberto = false, consertando = false, refazendo = false, description = '00:00 A' } = {},
) => {
  const card = {
    title: 'T', coverText: '', description, tagsText: '', titleSuggestions: [], thumbSuggestions: [],
    showDescription: aberto, rotuloIa: 'Regerar', metadadosEmVoo: null, save: vi.fn(), setTitle: vi.fn(),
    generateMetadataClaude: { mutate: vi.fn() }, meta,
    capitulos: { consertando, refazendo, refazer: vi.fn() },
  } as unknown as EstadoDoCard;
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider><TextosDoCorte card={card} cut={{ id: 'c1' } as Corte} /></ToastProvider>
    </QueryClientProvider>,
  );
};
const botoes = (html: string) => html.split('Refazer capítulos').length - 1;

it('o aviso traz o botão que resolve, mesmo com o bloco fechado', () => {
  expect(botoes(desenhar({ avisos_dos_capitulos: ['estão fora de ordem'] }))).toBe(1);
});

it('o conserto que não deu diz por quê e oferece refazer', () => {
  const html = desenhar({ avisos_dos_capitulos: [], conserto_que_nao_deu: 'o ponto 9 não existe' });
  expect(html).toContain('Não deu para conferir o tempo dos capítulos: o ponto 9 não existe.');
  expect(botoes(html)).toBe(1);
});

it('com tudo certo, o botão só aparece com a descrição aberta, e nunca em dobro', () => {
  expect(botoes(desenhar({ avisos_dos_capitulos: [] }))).toBe(0);
  expect(botoes(desenhar({ avisos_dos_capitulos: [] }, { aberto: true }))).toBe(1);
  expect(botoes(desenhar({ avisos_dos_capitulos: ['x'] }, { aberto: true }))).toBe(1);
  expect(botoes(desenhar({ avisos_dos_capitulos: [] }, { aberto: true, description: '' }))).toBe(0);
});

it('enquanto acerta, diz isso no lugar do aviso que vai sumir', () => {
  const html = desenhar({ avisos_dos_capitulos: ['x'] }, { consertando: true });
  expect(html).toContain('Acertando o tempo dos capítulos');
  expect(html).not.toContain('não vai mostrar');
});

it('enquanto refaz, a descrição não se edita', () => {
  const meta = { avisos_dos_capitulos: [] };
  expect(desenhar(meta, { aberto: true, refazendo: true })).toContain('<fieldset disabled');
  expect(desenhar(meta, { aberto: true })).not.toContain('<fieldset disabled');
});
