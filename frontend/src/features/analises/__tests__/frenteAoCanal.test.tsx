import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { ComparacaoComOCanal, FrenteAoCanal, VideoFrenteAoCanal } from '../api';

// RN-68: cada vídeo com o número, o normal do canal e a diferença, em palavras simples.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  return { lista: {} as object, status: {} as object };
});
vi.mock('../useFrenteAoCanal', () => ({ VIDEOS_POR_PAGINA: 20, useFrenteAoCanal: () => h.lista }));
vi.mock('../useAnalises', async (original) => ({
  ...(await original<typeof import('../useAnalises')>()),
  useYoutubeStatsStatus: () => h.status,
}));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));

import { AnalisesPage } from '../AnalisesPage';
import { FrenteAoCanalSecao } from '../FrenteAoCanalSecao';
import { falarDaBase, falarDaDiferenca, falarDaEspera, falarDoAndamento, falarDosNovos } from '../frenteAoCanal';

const comparacao = (extra: Partial<ComparacaoComOCanal> = {}): ComparacaoComOCanal => ({
  valor: 1200, mediana: 1000, diferenca: 20, base: 45, base_desde: '2026-07-03', faltam: 0, ...extra,
});
const video = (extra: Partial<VideoFrenteAoCanal> = {}): VideoFrenteAoCanal => ({
  video_id: 'abc', titulo: 'O corte da semana', duracao_seg: 600, publicado_em: '2026-10-01',
  estado: 'medido', tenta_de_novo_em: null, views: comparacao(),
  retencao: comparacao({ valor: 40, mediana: 35, diferenca: 5, base: 20 }), ...extra,
});
const dados = (extra: Partial<FrenteAoCanal> = {}): FrenteAoCanal => ({
  total: 1, medidos: 1, na_fila: 0, em_curso: 0, proximo_fecha_em: null, tipo_pela_duracao: 0, videos: [video()], ...extra,
});
const texto = (html: string) => [...html.matchAll(/>([^<]+)/g)].map((m) => m[1]).join(' ').replace(/\s+/g, ' ');
const montar = (no = <FrenteAoCanalSecao />, rota = '/') =>
  renderToStaticMarkup(
    <MemoryRouter initialEntries={[rota]}>
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>{no}</ToastProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );

beforeEach(() => {
  h.status = { data: { total: 3, videos: [] } };
  h.lista = { data: dados() };
});

describe('as frases', () => {
  it('a diferença diz quanto e para que lado, sem elogio nem causa', () => {
    expect(falarDaDiferenca(comparacao(), '%')).toBe('20% acima do normal');
    expect(falarDaDiferenca(comparacao({ diferenca: -12.5 }), '%')).toBe('12,5% abaixo do normal');
    expect(falarDaDiferenca(comparacao({ diferenca: -1 }), 'pontos')).toBe('1 ponto abaixo do normal');
    expect(falarDaDiferenca(comparacao({ diferenca: 0 }), '%')).toBe('igual ao normal');
    expect(falarDaDiferenca(comparacao({ diferenca: null }), '%')).toBeNull();
  });

  it('a base diz quantos vídeos e desde quando, ou quantos faltam', () => {
    expect(falarDaBase(comparacao(), String)).toBe('normal: 1000 · 45 vídeos desde 03/07/26');
    const sem = { mediana: null, diferenca: null };
    expect(falarDaBase(comparacao({ ...sem, faltam: 8 }), String)).toBe('Ainda sem base: faltam 8 vídeos medidos de antes dele.');
    expect(falarDaBase(comparacao({ ...sem, faltam: 1 }), String)).toContain('falta 1 vídeo medido');
  });

  it('cada espera tem o seu motivo', () => {
    expect(falarDaEspera(video())).toBeNull();
    expect(falarDaEspera(video({ estado: 'na_fila' }))).toContain('espera a vez');
    expect(falarDaEspera(video({ estado: 'falhou', tenta_de_novo_em: '2026-11-02' }))).toContain('a partir de 02/11/26');
    expect(falarDaEspera(video({ estado: 'falhou' }))).toContain('parou de tentar');
  });

  it('enquanto faltar vídeo antigo, avisa que o normal ainda pode mudar', () => {
    expect(falarDoAndamento(dados({ medidos: 60, na_fila: 240 }))).toContain('60 de 300 vídeos medidos');
    expect(falarDoAndamento(dados({ medidos: 60, na_fila: 240 }))).toContain('ainda pode mudar');
    expect(falarDoAndamento(dados({ medidos: 300 }))).toBe('300 vídeos medidos.');
    expect(falarDoAndamento(dados({ medidos: 0 }))).toBe('Nenhum vídeo medido ainda.');
  });
});

describe('a seção', () => {
  it('mostra o número, o normal e a diferença das views e da retenção', () => {
    const t = texto(montar());
    expect(t).toContain('O corte da semana');
    expect(t).toMatch(/1\.200 · 20% acima do normal normal: 1\.000 · 45 vídeos/);
    expect(t).toMatch(/40% · 5 pontos acima do normal normal: 35% · 20 vídeos/);
  });

  it('diz quantos ainda não fecharam os 28 dias, mesmo quando são todos', () => {
    const novos = { em_curso: 12, proximo_fecha_em: '2026-12-28' };
    const frase = '12 vídeos ainda não completaram 28 dias e ficam fora da conta; o próximo completa em 28/12/26.';
    expect(falarDosNovos(dados(novos))).toBe(frase);
    expect(falarDosNovos(dados())).toBeNull();
    h.lista = { data: dados(novos) };
    expect(texto(montar())).toContain(frase);
    h.lista = { data: dados({ ...novos, total: 0, medidos: 0, videos: [] }) };
    expect(texto(montar())).toContain(frase);
    expect(montar()).not.toContain('Nenhum corte no ar');
  });

  it('o vídeo na fila aparece sem número nenhum', () => {
    h.lista = { data: dados({ medidos: 0, na_fila: 1, videos: [video({ estado: 'na_fila', views: null, retencao: null })] }) };
    const t = texto(montar());
    expect(t).toContain('espera a vez de ser medido');
    expect(t).not.toContain('normal:');
  });

  it('diz quantos tiveram o tipo decidido só pela duração', () => {
    h.lista = { data: dados({ tipo_pela_duracao: 7 }) };
    expect(texto(montar())).toContain('7 não saíram por este app');
  });

  it('só mostra as páginas quando há mais de uma', () => {
    expect(montar()).not.toContain('Páginas da comparação');
    h.lista = { data: dados({ total: 41 }) };
    expect(texto(montar())).toContain('1 de 3');
  });

  it('carregando, com erro e sem vídeo do tipo têm cada um o seu estado', () => {
    h.lista = {};
    expect(montar()).toContain('Carregando a comparação com o canal…');
    h.lista = { isError: true, error: new Error('caiu') };
    expect(montar()).toContain('Não consegui carregar a comparação com o canal');
    h.lista = { data: dados({ total: 0, videos: [] }) };
    expect(montar()).toContain('Nenhum corte no ar');
  });

  it('some enquanto nada foi sincronizado: a aba já diz o que fazer', () => {
    h.status = { data: { total: 0, videos: [] } };
    expect(montar()).not.toContain('Cada vídeo frente ao canal');
  });

  it('mora na aba Desempenho YouTube, e só nela', () => {
    expect(montar(<AnalisesPage />, '/?aba=youtube')).toContain('Cada vídeo frente ao canal');
    expect(montar(<AnalisesPage />)).not.toContain('Cada vídeo frente ao canal');
  });
});
