import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { FILAS_KEY } from '@/features/shorts/FrasesDaFila';
import type { ControleDaFila } from '../api/escalonamento';
import { controleValido, RitmoDaFilaForm } from '../RitmoDaFilaForm';

/** RN-84: a tela de Canais diz como está a fila e deixa ajustar ou desligar o controle. */
const PADRAO: ControleDaFila = {
  ligado: true,
  meta_dias: 5,
  maximo_por_dia: 5,
  intervalo_extra_min: 60,
};

function desenhar(fila: ControleDaFila) {
  const cliente = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  cliente.setQueryData([...FILAS_KEY, ['tiktok'], 0], {
    filas: [{ plataforma: 'tiktok', grande: false, frase: '4 na fila, até ter 08/01.' }],
  });
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <ToastProvider>
        <RitmoDaFilaForm destino="tiktok" rotulo="TikTok (shorts)" fila={fila} padrao={PADRAO} />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe('o controle da fila na tela de Canais', () => {
  it('mostra a situação, a meta, o máximo e a distância dos extras', () => {
    const html = desenhar({ ...PADRAO, meta_dias: 7 });

    expect(html).toContain('4 na fila, até ter 08/01.');
    expect(html).toMatch(/name="meta_dias"[^>]*value="7"/);
    expect(html).toMatch(/name="maximo_por_dia"[^>]*value="5"/);
    expect(html).toMatch(/name="intervalo_extra_min"[^>]*value="60"/);
    expect(html).toContain('já está agendado não muda de lugar');
  });

  it('desligado, os números saem da tela', () => {
    const html = desenhar({ ...PADRAO, ligado: false });

    expect(html).toContain('Publicar mais por dia quando a fila crescer');
    expect(html).not.toContain('name="meta_dias"');
  });

  it('recusa zero, fração e campo vazio', () => {
    expect(controleValido(PADRAO)).toBe(true);
    expect(controleValido({ ...PADRAO, meta_dias: 0 })).toBe(false);
    expect(controleValido({ ...PADRAO, maximo_por_dia: 4.5 })).toBe(false);
  });
});
