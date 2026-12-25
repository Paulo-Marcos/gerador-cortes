import { describe, expect, it } from 'vitest';
import { filtrarProjetos, type FilterKey } from '../bibliotecaFiltros';
import { construirEtapas } from '../PipelineProgress';
import { proximoPasso } from '../proximoPasso';
import { emAnalise, estadoDoProjeto } from '../statusMaps';
import { temProjetoAtivo } from '../useProjetos';
import { projeto } from './fixtures/projetoDaSala';

// RN-61: a live transcrita que espera a vez atrás de outra está em `pronto`, como a antiga
// que ninguém pediu para analisar. Só a antiga pode chamar o operador.
const antiga = projeto({ id: 'antiga', status: 'pronto', analise_pedida: false });
const naFila = projeto({ id: 'fila', status: 'pronto', analise_pedida: true });
// Entre as duas IAs, ou enquanto saem os trechos: os cortes já dizem o que fazer.
const nosTrechos = projeto({
  id: 'trechos',
  status: 'analisado',
  analise_pedida: true,
  total_cortes: 3,
});

describe('a live na fila da análise automática', () => {
  it('está em análise, e não "Pronta para analisar"', () => {
    expect(estadoDoProjeto(naFila).key).toBe('analise');
    expect(estadoDoProjeto(antiga).key).toBe('a-analisar');
  });

  it('manda acompanhar, em vez de oferecer uma segunda análise', () => {
    expect(proximoPasso(naFila).texto).toBe('Acompanhar a análise');
    expect(construirEtapas(naFila).find((e) => e.label === 'Analisado')?.estado).toBe('em-curso');
  });

  it('entra no filtro "Em análise", e só nele', () => {
    const ids = (filtro: FilterKey) =>
      filtrarProjetos([antiga, naFila], { filtro, busca: '', ordem: 'recentes' }).map((p) => p.id);
    expect(ids('analise')).toEqual(['fila']);
    expect(ids('para_analisar')).toEqual(['antiga']);
    expect(ids('edicao')).toEqual([]);
  });

  it('mantém a Biblioteca se atualizando, porque anda sem gesto na tela', () => {
    expect(temProjetoAtivo([antiga, naFila])).toBe(true);
    expect(temProjetoAtivo([antiga])).toBe(false);
    expect(temProjetoAtivo(undefined)).toBe(false);
  });

  it('com os cortes propostos, volta a ser do operador', () => {
    expect(emAnalise(nosTrechos)).toBe(false);
    expect(estadoDoProjeto(nosTrechos).key).toBe('analisado');
  });

  it('a live que ainda não carregou não está em análise', () => {
    expect(emAnalise(undefined)).toBe(false);
  });
});
