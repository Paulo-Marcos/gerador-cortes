import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import { ToastProvider } from '@/components/ui/toaster';
import type { Projeto } from '@/types/models';
import { AvisoDoVideoMontado } from '../AvisoDoVideoMontado';
import { filtrarProjetos } from '../bibliotecaFiltros';
import { ProjetoCardAp } from '../ProjetoCardAp';
import { proximoPasso } from '../proximoPasso';
import { esperaAnalise } from '../statusMaps';
import { projeto } from './fixtures/projetoDaSala';

// RN-69: na Biblioteca, o vídeo montado não é uma live: não se analisa nem se baixa.

const h = vi.hoisted(() => ({ itens: [] as OverflowMenuItem[] }));
vi.mock('@/components/ui/overflow-menu', () => ({
  OverflowMenu: ({ items }: { items: OverflowMenuItem[] }) => {
    h.itens = items;
    return null;
  },
}));

const montado = (campos: Partial<Projeto> = {}) =>
  projeto({
    youtube_url: '', canal_origem: '', data_live: '', status: 'pronto', total_cortes: 1, total_aprovados: 1,
    video_montado: { tema_id: 't1', sem_correcao: [] }, ...campos,
  });
const html = (no: React.ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider><MemoryRouter>{no}</MemoryRouter></ToastProvider>
    </QueryClientProvider>,
  );
const rotulos = () => h.itens.map((i) => i.label);

describe('o cartão do vídeo montado', () => {
  it('diz o que ele é, e que está montando em vez de baixando', () => {
    expect(html(<ProjetoCardAp projeto={montado()} />)).toContain('Vídeo montado');
    const montando = html(<ProjetoCardAp projeto={montado({ status: 'baixando', progresso_download: 0 })} />);
    expect(montando).toContain('Montando');
    expect(montando).toContain('Acompanhar a montagem');
    expect(montando.replace(/<[^>]+>/g, ' ')).not.toMatch(/Baixando|download/i);
  });

  it('limpo, leva ao roteiro em vez de baixar de novo; a live continua baixando', () => {
    html(<ProjetoCardAp projeto={montado({ arquivos_limpos: true })} />);
    expect(rotulos()).toEqual(['Limpar a mídia pesada', 'Ver o roteiro', 'Remover projeto']);
    expect(h.itens[0].disabled).toBe(true);
    html(<ProjetoCardAp projeto={projeto({ arquivos_limpos: true })} />);
    expect(rotulos()).toEqual(['Baixar o vídeo de novo', 'Remover projeto']);
  });

  it('nunca espera análise, nem sem corte', () => {
    const semCorte = montado({ total_cortes: 0, total_aprovados: 0 });
    expect(esperaAnalise(semCorte)).toBe(false);
    expect(proximoPasso(semCorte)).toEqual({ texto: 'Abrir o vídeo', to: '/projetos/p1' });
    expect(proximoPasso(montado()).texto).toBe('Renderizar 1 corte');
  });

  it('entra na ordem pelo dia em que foi gerado, e não no fim da lista', () => {
    const lista = [
      projeto({ id: 'antiga', data_live: '20261101' }),
      projeto({ id: 'nova', data_live: '20261225' }),
      montado({ id: 'montado', criado_em: '2026-12-10T10:00:00' }),
    ];
    const ids = filtrarProjetos(lista, { filtro: 'todos', busca: '', ordem: 'recentes' }).map((p) => p.id);
    expect(ids).toEqual(['nova', 'montado', 'antiga']);
  });
});

describe('o aviso do que é manual', () => {
  const aviso = (semCorrecao: string[], conferirAWebcam = true) =>
    html(<AvisoDoVideoMontado montado={{ tema_id: 't1', sem_correcao: semCorrecao }} conferirAWebcam={conferirAWebcam} />);

  it('diz que o crédito é à mão e leva ao roteiro', () => {
    expect(aviso([])).toContain('sem o crédito delas: acrescente à mão');
    expect(aviso([])).toContain('href="/temas/t1/montagem"');
    expect(aviso([])).not.toContain('webcam');
  });

  it('pede para conferir a boca nas passagens sem medida, só onde se vê o vídeo', () => {
    expect(aviso(['a'])).toContain('Em uma passagem não deu para medir a webcam');
    expect(aviso(['a', 'b'])).toContain('Em 2 passagens');
    expect(aviso(['a'], false)).not.toContain('webcam');
  });

  it('não aparece numa live', () => {
    expect(renderToStaticMarkup(<AvisoDoVideoMontado montado={null} />)).toBe('');
  });
});
