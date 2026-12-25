import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Location } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { saiDasConfiguracoes, secaoDaBusca } from '../ChannelsPage';

// "Pesos do ranking" abria Configurações no topo, com o item uns 3.300 px abaixo.

const busca = (texto: string) => secaoDaBusca(new URLSearchParams(texto));
const em = (search: string) => ({ pathname: '/canais', search }) as Location;

describe('a seção das Configurações na URL', () => {
  it('abre a área pedida; desconhecida ou em outra aba, a visão geral', () => {
    expect(busca('secao=pesos')).toBe('pesos');
    expect(busca('')).toBeNull();
    expect(busca('secao=nao-existe')).toBeNull();
    expect(busca('aba=aplicacao&secao=pesos')).toBeNull();
  });

  it('o botão do Ranking leva a ela', () => {
    const ranking = readFileSync(resolve(__dirname, '../../lives/RankingLivesPage.tsx'), 'utf8');
    const destino = /texto: 'Pesos do ranking',\s*onClick: \(\) => navigate\('([^']+)'\)/.exec(ranking)?.[1];
    expect(destino).toBeDefined();
    expect(busca(destino!.split('?')[1])).toBe('pesos');
  });

  it('trocar de seção pelo voltar do navegador passa pela guarda do formulário', () => {
    expect(saiDasConfiguracoes(em('?secao=pesos'), em(''))).toBe(true);
    expect(saiDasConfiguracoes(em('?secao=pesos'), em('?secao=pesos'))).toBe(false);
  });
});
