import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { AcoesRapidasDoShort } from '../AcoesRapidasDoShort';
import type { ShortSugerido } from '../shortsApi';
import { PRONTOS_KEY } from '../useShortsProntos';

// RN-51: antes, sem capa, a rede escolhia um quadro; agora o envio para e pergunta.
// As telas que mostram um short sem capa não podem seguir prometendo o quadro qualquer.

vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
const { default: ShortsProntosPage } = await import('../ShortsProntosPage');

function renderizar(conteudo: ReactNode, preparar?: (qc: QueryClient) => void) {
  const qc = new QueryClient();
  preparar?.(qc);
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{conteudo}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('o aviso de short sem capa', () => {
  it('no trecho, diz que não vai ao YouTube nem ao TikTok sem confirmar', () => {
    const short = { id: 's1', corte_id: 'c1', status: 'aprovado', gancho_tela: 'g' } as ShortSugerido;
    const html = renderizar(<AcoesRapidasDoShort short={short} corteId="c1" faltaCapa onAbrirCapa={() => undefined} />);
    expect(html).toContain('sem ela, não vai ao YouTube nem ao TikTok sem você confirmar.');
    expect(html).not.toContain('quadro');
  });

  it.each([
    [false, 'sem capa: pede confirmação'],
    [true, 'trocar a capa'],
  ])('em Prontos, com capa: %s, a nota é "%s"', (tem_capa, nota) => {
    const pronto = {
      id: 's1', corte_id: 'c1', numero: 1, titulo: 'T', duracao_seg: 30, publicadas: [], pendentes: ['tiktok'],
      post: { gerado: true, titulo: 'Post', hashtags: 1 }, capa: { tem_capa, instante_seg: 0 },
    };
    const html = renderizar(<ShortsProntosPage />, (qc) => qc.setQueryData(PRONTOS_KEY, { shorts: [pronto] }));
    expect(html).toContain(nota);
    expect(html).not.toContain('a rede escolhe um quadro');
  });
});
