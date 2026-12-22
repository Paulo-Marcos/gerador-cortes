import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { Corte } from '@/types/models';
import { CorteLinhaAp } from '../CorteLinhaAp';

// RN-53 (#568): na lista da live, o corte das duas IAs leva os dois selos e as
// duas sugestões; o de uma IA só fica como era.

const linha = (extra: Partial<Corte>) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <CorteLinhaAp
            projetoId="p1"
            corte={
              {
                id: 'c7',
                numero: 7,
                status: 'proposto',
                inicio_seg: 600,
                fim_seg: 1500,
                inicio_hms: '00:10:00',
                fim_hms: '00:25:00',
                ...extra,
              } as unknown as Corte
            }
            status={statusExportPendente({ corte_id: 'c7', numero: 7, titulo: 'Pedro II' })}
            onEnviarYoutube={() => {}}
            onInformarUrl={() => {}}
            onLiberarPublicacao={() => {}}
            podeSubir={false}
            podeDescer={false}
            reordenando={false}
            onMover={() => {}}
            enviando={false}
          />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );

describe('a linha do corte juntado', () => {
  it('mostra quem propôs e o intervalo de cada IA, sem trocar o do corte', () => {
    const html = linha({
      origem_analise: 'claude+gemini',
      sugestoes_ia: [
        { modelo: 'claude', inicio_seg: 600, fim_seg: 1200, titulo: '' },
        { modelo: 'gemini', inicio_seg: 900, fim_seg: 1500, titulo: '' },
      ],
    });
    expect(html).toContain('aria-label="Proposto pelo Claude"');
    expect(html).toContain('aria-label="Proposto pelo Gemini"');
    const texto = html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
    expect(texto).toContain('00:10:00 → 00:25:00 Claude 00:10:00 → 00:20:00 Gemini 00:15:00 → 00:25:00');
  });

  it('o corte de uma IA só leva um selo e nenhuma sugestão', () => {
    const html = linha({ origem_analise: 'claude', sugestoes_ia: [] });
    expect(html).toContain('Proposto pelo Claude');
    expect(html).not.toContain('Proposto pelo Gemini');
    expect(html).not.toContain('O que cada IA sugeriu');
  });
});
