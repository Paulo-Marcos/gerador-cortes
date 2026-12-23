import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import { erroDoRitmo, exemploDoRitmo, RitmoDasCenasForm } from '../RitmoDasCenasForm';
import { RitmoDasCenasSection } from '../RitmoDasCenasSection';

// D-1338 (RN-56): o ritmo de leitura das cenas é do canal, escolhido na tela de Canais.
const RITMO = {
  palavras_por_minuto: 200,
  tempo_maximo_seg: 10,
  padrao_palavras_por_minuto: 150,
  padrao_tempo_maximo_seg: 15,
  ritmo_minimo: 90,
  ritmo_maximo: 240,
  tempo_maximo_menor_seg: 6,
  tempo_maximo_maior_seg: 30,
  segundos_para_achar: 2,
};

const enviado = vi.hoisted(() => ({ corpo: null as unknown }));
vi.mock('@/features/channels/api/ritmoDasCenas', () => ({
  ritmoDasCenasApi: {
    ler: () => Promise.resolve(RITMO),
    salvar: (corpo: object) => {
      enviado.corpo = corpo;
      return Promise.resolve({ ...RITMO, ...corpo });
    },
  },
}));

describe('o aviso do ritmo', () => {
  it('aceita os limites que o backend manda', () => {
    expect(erroDoRitmo('90', '6', RITMO)).toBeNull();
    expect(erroDoRitmo('240', '30', RITMO)).toBeNull();
  });

  it.each(['89', '241', '', '150.5'])('recusa o ritmo "%s"', (palavras) => {
    expect(erroDoRitmo(palavras, '15', RITMO)).toContain('90 a 240 palavras por minuto');
  });

  it.each(['5', '31', '', '7.5'])('recusa o tempo máximo "%s"', (maximo) => {
    expect(erroDoRitmo('150', maximo, RITMO)).toContain('6 a 30 segundos');
  });
});

describe('o formulário do ritmo', () => {
  it('mostra o ritmo do canal, o padrão ao lado e o efeito num card', () => {
    const html = renderToStaticMarkup(
      <RitmoDasCenasForm ritmo={RITMO} pending={false} erroDoServidor={null} onSave={() => {}} />,
    );
    expect(html).toContain('value="200"');
    expect(html).toContain('value="10"');
    expect(html).toContain('padrão: 150 palavras por minuto, até 15 s');
    expect(html).toContain('Um card de 20 palavras fica 8 s em tela.');
    expect(html).not.toContain('role="alert"');
  });

  it('o exemplo para no tempo máximo da cena', () => {
    expect(exemploDoRitmo(150, 15, 2)).toContain('fica 10 s');
    expect(exemploDoRitmo(90, 6, 2)).toContain('fica 6 s');
  });

  it('mostra o erro que o servidor devolveu', () => {
    const html = renderToStaticMarkup(
      <RitmoDasCenasForm ritmo={RITMO} pending={false} erroDoServidor="O backend caiu." onSave={() => {}} />,
    );
    expect(html).toContain('role="alert"');
    expect(html).toContain('O backend caiu.');
  });
});

describe('a seção na tela de Canais', () => {
  let tela: ReturnType<typeof montarComElementos>;
  afterEach(() => tela.limpar());

  it('carrega o ritmo do canal, mostra o efeito ao digitar e grava o que foi digitado', async () => {
    tela = montarComElementos(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <RitmoDasCenasSection />
        </ToastProvider>
      </QueryClientProvider>,
    );
    await assentar();
    expect(tela.porId('ritmo-palavras').props.value).toBe('200');

    await tela.digitar(tela.porId('ritmo-palavras'), '120');
    await tela.digitar(tela.porId('ritmo-maximo'), '20');
    expect(tela.achar((n) => n.textContent === 'Um card de 20 palavras fica 12 s em tela.').length).toBeGreaterThan(0);

    const formulario = tela.achar((n) => n.nodeName === 'FORM')[0];
    await tela.disparar(formulario, 'onSubmit', { preventDefault: () => {} });
    await assentar();
    expect(enviado.corpo).toEqual({ palavras_por_minuto: 120, tempo_maximo_seg: 20 });
  });
});
