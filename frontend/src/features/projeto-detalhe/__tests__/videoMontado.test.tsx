import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { acoesDoWorkspace } from '../acoesDoWorkspace';
import { textosDoProgresso } from '../avisoDoProgresso';
import { listaVaziaDoWorkspace, subDoWorkspace } from '../cortesDoWorkspace';
import { FalhaDaLive } from '../FalhaDaLive';
import { barraDoWorkspace, proximaAcaoDaLive } from '../rodapeDoWorkspace';

// RN-69: a tela do vídeo montado não oferece o que o backend recusa, nem fala em live.

const menu = (montado: boolean) => {
  const nada = vi.fn();
  const acoes = acoesDoWorkspace({
    youtubeUrl: montado ? '' : 'https://youtu.be/x', temCortes: true, montado, abrindoPasta: false, refazendoTranscricao: false,
    novoCorte: nada, reanalisar: nada, refazerTranscricao: nada, auditar: nada, abrirPasta: nada,
  });
  return acoes.flatMap((a) => (a.menu ? a.menu.map((i) => ('label' in i ? i.label : '')) : [a.texto]));
};
const passo = (statusDoProjeto: 'baixando' | 'pronto' | 'erro', montado = true) =>
  proximaAcaoDaLive({
    cortes: [], statusList: [], prontidao: { total: 0, liberado: false, detalhe: '' },
    arquivosLimpos: false, carregando: false, analisando: false, statusDoProjeto, montado,
  });
const barra = (acao: ReturnType<typeof passo>) =>
  barraDoWorkspace(acao, { analisar: vi.fn(), aprovarPropostos: vi.fn(), renderizar: vi.fn(), publicar: vi.fn() });
const falha = (video_montado: { tema_id: string; sem_correcao: string[] } | null) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider><FalhaDaLive projeto={{ id: 'v1', erro_msg: 'Acabou o disco.', video_montado }} /></ToastProvider>
    </QueryClientProvider>,
  );

describe('a tela do vídeo montado', () => {
  it('não oferece analisar, refazer a transcrição, auditar nem ver no YouTube', () => {
    expect(menu(true)).toEqual(['Novo corte', 'Abrir a pasta do projeto']);
    expect(menu(false)).toEqual([
      'Ver no YouTube', 'Novo corte', 'Reanalisar', 'Refazer transcrição', 'Auditar análise', 'Abrir a pasta do projeto',
    ]);
  });

  it('enquanto monta, diz que monta e em que passo está', () => {
    expect(barra(passo('baixando'))?.primario?.texto).toBe('Montando o vídeo…');
    expect(barra(passo('baixando', false))?.primario?.texto).toBe('Preparando a live…');
    const aviso = (mensagem?: string) => textosDoProgresso({ status: 'baixando', progresso: 0, mensagem }, true);
    expect(aviso('Conferindo a sincronia da webcam nas lives')).toEqual({
      titulo: 'Montando o vídeo', detalhe: 'Conferindo a sincronia da webcam nas lives',
    });
    expect(aviso('Montando o vídeo').detalhe).toBeUndefined();
  });

  it('na espera e na falha, a lista e o resumo falam da montagem, e não de download', () => {
    const vazia = (status: 'baixando' | 'erro') => listaVaziaDoWorkspace('', false, true, 0, passo(status).tipo, true);
    expect(vazia('baixando')).toEqual({ texto: 'O corte aparece aqui quando a montagem terminar', ofereceAnalise: false });
    expect(vazia('erro')).toEqual({ texto: 'A montagem parou antes de ter um corte', ofereceAnalise: false });
    const resumo = subDoWorkspace({
      duracao: '3:10', cortes: 0, fires: 0, publicados: 0, agendados: 0, arquivosLimpos: false, semVideo: true, montado: true,
    });
    expect(resumo).toBe('3:10 de vídeo · 0 cortes · 0 fire · nenhum no ar · vídeo ainda não montado');
  });

  it('sem corte nenhum, manda criar um, e não analisar', () => {
    const acao = passo('pronto');
    expect(barra(acao)).toBeUndefined();
    const vazia = listaVaziaDoWorkspace('', false, true, 0, acao.tipo);
    expect(vazia).toEqual({ texto: expect.stringContaining('Novo corte'), ofereceAnalise: false });
    expect(passo('pronto', false).tipo).toBe('analisar');
  });

  it('a falha é da montagem, e o Reiniciar também', () => {
    const montagem = falha({ tema_id: 't1', sem_correcao: [] });
    expect(montagem).toContain('A montagem deste vídeo falhou');
    expect(montagem).toContain('Reiniciar a montagem');
    expect(falha(null)).toContain('Reiniciar a live');
  });
});
