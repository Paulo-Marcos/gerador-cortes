import { describe, expect, it } from 'vitest';
import { proximoPasso } from '../proximoPasso';
import { projeto } from './fixtures/projetoDaSala';

// D-1148 (H-15; DIRECAO §7.1): o próximo passo da live, a ação do cartão da grade.
// D-1282: a escolha da live do "Continue" (`liveDoDestaque`) saiu com a sala.

describe('proximoPasso', () => {
  it.each([
    ['erro', projeto({ status: 'erro' }), 'Ver o que falhou', '/projetos/p1'],
    ['baixando', projeto({ status: 'baixando' }), 'Acompanhar o download', '/projetos/p1'],
    ['transcrevendo', projeto({ status: 'transcrevendo' }), 'Acompanhar a transcrição', '/projetos/p1'],
    ['analisando', projeto({ status: 'analisando' }), 'Acompanhar a análise', '/projetos/p1'],
    ['sem cortes', projeto(), 'Analisar com a IA', '/projetos/p1/cortes'],
    ['propostos', projeto({ total_cortes: 6 }), 'Revisar 6 cortes', '/projetos/p1/cortes'],
    [
      'aprovados sem render',
      projeto({ total_cortes: 6, total_aprovados: 4, total_video_pronto: 1 }),
      'Renderizar 3 cortes',
      '/projetos/p1/post-production',
    ],
    [
      'sem metadados',
      projeto({ total_cortes: 6, total_aprovados: 4, total_video_pronto: 4, total_com_meta: 3 }),
      'Escrever os metadados de 1 corte',
      '/projetos/p1/metadados',
    ],
    [
      'pronta para publicar',
      projeto({ total_cortes: 6, total_aprovados: 6, total_video_pronto: 6, total_com_meta: 6 }),
      'Publicar 6 cortes',
      '/projetos/p1/final-review',
    ],
    [
      'tudo no ar',
      projeto({ total_cortes: 2, total_aprovados: 2, total_video_pronto: 2, total_com_meta: 2, total_publicados: 2 }),
      'Ver os cortes no ar',
      '/projetos/p1/cortes',
    ],
  ])('%s → "%s"', (_, p, texto, to) => {
    expect(proximoPasso(p)).toEqual({ texto, to });
  });

  it('live toda no ar não pede metadados nem render, mesmo com as contagens atrás', () => {
    const noAr = projeto({ total_cortes: 4, total_aprovados: 4, total_publicados: 4 });
    expect(proximoPasso(noAr)).toEqual({ texto: 'Ver os cortes no ar', to: '/projetos/p1/cortes' });
  });
});
