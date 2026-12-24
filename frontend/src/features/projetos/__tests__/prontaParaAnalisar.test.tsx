import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Projeto } from '@/types/models';
import { contarPorFiltro, filtrarProjetos, type FilterKey } from '../bibliotecaFiltros';
import { construirEtapas } from '../PipelineProgress';
import { ProjetoCardAp } from '../ProjetoCardAp';
import { proximoPasso } from '../proximoPasso';
import { casaEsperaVoce, estadoDaCasa } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// RN-01: a ingestão para em `pronto`, e só o operador manda analisar. A Biblioteca lia
// `pronto` como `analisando`: a live só baixada girava "Em análise" sem nada rodando.

const baixada = projeto({ status: 'pronto' });
const analisando = projeto({ status: 'analisando' });
const semCortes = projeto({ status: 'analisado' });
// A live que caiu em erro com cortes e teve a transcrição refeita volta a `pronto` (RN-02).
const comCortes = projeto({ status: 'pronto', total_cortes: 4 });

const cartao = (p: Projeto) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <ProjetoCardAp projeto={p} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
const texto = (html: string) => html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ');

describe('a live só baixada', () => {
  it('diz que está pronta para analisar, sem giro', () => {
    const html = cartao(baixada);
    expect(texto(html)).toContain('Pronta para analisar');
    expect(html).not.toContain('Em análise');
    expect(html).not.toContain('data-tom="curso"');
  });

  it('leva à tela da live com o nome que a ação tem lá', () => {
    expect(proximoPasso(baixada)).toEqual({ texto: 'Analisar com a IA', to: '/projetos/p1' });
  });

  it('não conta a análise como começada', () => {
    expect(construirEtapas(baixada).find((e) => e.label === 'Analisado')?.estado).toBe('pendente');
    expect(texto(cartao(baixada))).toContain('1 de 6 · falta Analisado');
  });

  it('na frase da casa espera por você, em vez de estar a caminho', () => {
    expect(estadoDaCasa([baixada])).toBe('1 live espera você.');
    // D-1289: só aprovar e publicar acendem a frase.
    expect(casaEsperaVoce([baixada])).toBe(false);
  });

  it('com a análise rodando, segue "Em análise", com giro', () => {
    const html = cartao(analisando);
    expect(texto(html)).toContain('Em análise');
    expect(html).toContain('data-tom="curso"');
    expect(html).toContain('Acompanhar a análise');
  });
});

describe('os filtros', () => {
  const todas = [baixada, analisando, semCortes, comCortes].map((p, i) => ({ ...p, id: `p${i}` }));
  const ids = (filtro: FilterKey) =>
    filtrarProjetos(todas, { filtro, busca: '', ordem: 'recentes' }).map((p) => p.id);

  it('separam a que espera a análise da que está sendo analisada', () => {
    expect(ids('para_analisar')).toEqual(['p0']);
    expect(ids('analise')).toEqual(['p1']);
    expect(contarPorFiltro(todas)).toMatchObject({ para_analisar: 1, analise: 1 });
  });

  it('a `pronto` que já tem cortes fica em "Editando"', () => {
    expect(ids('edicao')).toEqual(['p3']);
  });
});

describe('a live `pronto` que já tem cortes', () => {
  it('segue pelos cortes: analisar de novo somaria cortes aos que existem', () => {
    expect(proximoPasso(comCortes).texto).toBe('Revisar 4 cortes');
    const lido = texto(cartao(comCortes));
    expect(lido).toContain('Analisada');
    expect(lido).toContain('2 de 6 · falta Bruto');
  });
});

describe('a live analisada sem nenhum corte', () => {
  it('conta a análise como feita, como no workspace', () => {
    const lido = texto(cartao(semCortes));
    expect(lido).toContain('Analisada');
    expect(lido).toContain('2 de 6 · falta Bruto');
    expect(lido).not.toContain('falta Analisado');
  });
});
