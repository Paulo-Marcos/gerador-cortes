import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { Select } from '@/components/ui/select';

// D-1177 (auditoria da D-1176) · O select de live de "Proposta × Final" mostra a live escolhida
// e, quando a escolha some (Voltar do navegador tira o `?live=`, ou a live foi apagada), volta
// ao placeholder. Com `value={undefined}` o Radix vira não-controlado e lê o estado interno,
// que guardou a primeira live escolhida: o gatilho seguia mostrando a live velha sobre o
// "Escolha uma live". Por isso o select é sempre controlado, e "nenhuma" é a string vazia,
// o valor que o Radix lê como placeholder.

const h = vi.hoisted(() => ({
  url: '',
  select: null as null | { value?: string },
}));

vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  useSearchParams: () => [new URLSearchParams(h.url), () => undefined],
}));
vi.mock('@/components/ui/select', () => ({
  Select: (props: { value?: string }) => {
    h.select = props;
    return null;
  },
}));
vi.mock('../useAnalises', () => ({
  useProjetosAnalises: () => ({ data: [{ id: 'p9', titulo_live: 'Live 9' }], isLoading: false }),
  useTelemetriaCortes: () => ({ data: undefined, isLoading: false, isError: false }),
}));

import { PropostaFinalTab } from '../PropostaFinalTab';

function abrir(url: string) {
  h.url = url;
  h.select = null;
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <PropostaFinalTab />
    </QueryClientProvider>,
  );
  return h.select as { value?: string } | null;
}

describe('D-1177 · o select de live é um seletor limpo', () => {
  it('sem live escolhida o select segue controlado, vazio: nunca `undefined`', () => {
    expect(abrir('')).toHaveProperty('value', '');
  });

  it('a live que some da URL (ou não existe mais) devolve o select ao vazio', () => {
    expect(abrir('live=p9')?.value).toBe('p9');
    expect(abrir('')?.value).toBe('');
    expect(abrir('live=apagada')?.value).toBe('');
  });
});

describe('D-1177 · o Select da Sala escura com valor vazio', () => {
  it('mostra o placeholder', async () => {
    const { Select: Real } = await vi.importActual<{ Select: typeof Select }>('@/components/ui/select');
    const html = renderToStaticMarkup(
      <Real opcoes={[{ valor: 'p9', rotulo: 'Live 9' }]} value="" onValueChange={() => undefined} placeholder="Selecione uma live…" />,
    );
    expect(html).toContain('data-placeholder');
    expect(html).toContain('Selecione uma live…');
    expect(html).not.toContain('Live 9');
  });
});
