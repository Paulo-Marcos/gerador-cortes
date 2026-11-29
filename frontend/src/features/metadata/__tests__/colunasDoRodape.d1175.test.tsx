import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Corte } from '@/types/models';
import { MetadataCard, type VarianteDoCard } from '../MetadataCard';
import { metadataKey } from '../useMetadataCard';

// D-1175: o rodapé ocupa duas colunas a partir de `lg` (1024 px). Onde a grade não declara as
// duas, o CSS cria a segunda sozinho, sem medida: a largura das capas passa a seguir o texto
// mais comprido dentro delas (um aviso longo partia a tela ao meio, de 1024 a 1279 px).

function grade(variant: VarianteDoCard): { secao: string[]; rodape: string[] } {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(metadataKey('c1'), { id: 'm1', corte_id: 'c1', titulo_youtube: 'Um título', tags_youtube: [] });
  qc.setQueryData(['capa-chatgpt', 'configuracao'], { projeto_url: '', fichas: [], maximo_de_fichas: 10 });
  const html = renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter>
            <MetadataCard projetoId="p1" cut={{ id: 'c1', numero: 1 } as unknown as Corte} variant={variant} />
          </MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
  const classes = (achado: RegExpMatchArray | null) => achado?.[1].split(' ') ?? [];
  return {
    secao: classes(html.match(/<section class="(grid gap-6[^"]*)"/)),
    rodape: classes(html.match(/<footer class="([^"]*)"/)),
  };
}

const duasColunas = (largura: string) => new RegExp(`^lg:grid-cols-\\[minmax\\(0,1fr\\)_${largura}\\]$`);

describe('D-1175 · de 1024 a 1279 px a segunda coluna é declarada, não improvisada', () => {
  it.each([
    ['tela', '352px'],
    ['modal', '380px'],
  ] as const)('na variante %s, a grade declara as duas colunas onde o rodapé ocupa duas', (variant, capas) => {
    const { secao, rodape } = grade(variant);
    expect(rodape).toContain('lg:col-span-2');
    expect(secao.filter((classe) => duasColunas(capas).test(classe))).toHaveLength(1);
  });

  it('na tela, a partir de 1280 px as capas voltam aos 420 px do desenho (§7.5)', () => {
    expect(grade('tela').secao).toContain('xl:grid-cols-[minmax(0,1fr)_420px]');
  });
});
