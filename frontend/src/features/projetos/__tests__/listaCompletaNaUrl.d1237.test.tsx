import { afterEach, describe, expect, it } from 'vitest';
import { Busca } from '@/components/ui/busca';
import { Chip } from '@/components/ui/chip';
import { Select } from '@/components/ui/select';
import { abrirTela, dosTipo, textoDe, type Props } from '@/features/editor/__tests__/telaSemDom';
import type { Projeto } from '@/types/models';
import { PREFERENCIA_BIBLIOTECA_KEY } from '../bibliotecaFiltros';
import { ListaCompleta } from '../ListaCompleta';
import { ProjetoCardAp } from '../ProjetoCardAp';

// D-1237 (DIRECAO §8.2) · A lista completa da Biblioteca: filtro, ordem e busca na URL. O
// filtro e a ordem também têm preferência salva (D-610). Decisão do controlador: a URL manda
// quando tem o parâmetro; sem ele, vale a preferência; mudar na tela grava as duas.

const live = (titulo_live: string, data_live: string, campos: Partial<Projeto> = {}) =>
  ({
    id: titulo_live,
    titulo_live,
    data_live,
    criado_em: data_live,
    status: 'analisado',
    total_cortes: 2,
    total_publicados: 0,
    arquivos_limpos: false,
    ...campos,
  }) as Projeto;

// Por data: Zelo, Meta, Abertura. Por título: Abertura, Meta, Zelo. "Publicados": só Meta.
const LIVES = [
  live('Zelo', '20261120'),
  live('Abertura', '20261001'),
  live('Meta', '20261110', { total_publicados: 2 }),
];

const preferencia = (filtro: string, ordem: string) => ({
  [PREFERENCIA_BIBLIOTECA_KEY]: JSON.stringify({ filtro, ordem }),
});

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function abrir(entrada: string, guardado: Record<string, string> = {}, antes: string[] = []) {
  await limpar();
  const tela = await abrirTela(entrada, () => ListaCompleta({ projetos: LIVES, onVoltar: () => undefined }), {
    guardado,
    antes,
  });
  limpar = tela.limpar;
  const chips = () => dosTipo(tela.arvore(), Chip).map((e) => e.props as Props & { pressionado: boolean; onClick: () => void });
  const busca = () => dosTipo(tela.arvore(), Busca)[0].props as Props & { value: string; aoMudar: (t: string) => void };
  const ordem = () => dosTipo(tela.arvore(), Select)[0].props as Props & { value: string; onValueChange: (v: string) => void };
  return {
    ...tela,
    filtro: () => textoDe(chips().find((c) => c.pressionado)!.children),
    ordem: () => ordem().value,
    busca: () => busca().value,
    lives: () => dosTipo(tela.arvore(), ProjetoCardAp).map((e) => (e.props.projeto as Projeto).titulo_live),
    parametros: () => Object.fromEntries(new URLSearchParams(tela.roteador.state.location.search)),
    salva: () => guardado[PREFERENCIA_BIBLIOTECA_KEY] && JSON.parse(guardado[PREFERENCIA_BIBLIOTECA_KEY]),
    filtrar: (rotulo: string) => tela.fazer(() => chips().find((c) => textoDe(c.children) === rotulo)!.onClick()),
    ordenar: (valor: string) => tela.fazer(() => ordem().onValueChange(valor)),
    digitar: (texto: string) => tela.fazer(() => busca().aoMudar(texto)),
  };
}

describe('D-1237 · a URL e a preferência salva', () => {
  it('sem parâmetro e sem preferência: o padrão (Todos, Mais recentes, sem busca)', async () => {
    const tela = await abrir('/projetos?ver=todas');
    expect([tela.filtro(), tela.ordem(), tela.busca()]).toEqual(['Todos', 'recentes', '']);
    expect(tela.lives()).toEqual(['Zelo', 'Meta', 'Abertura']);
  });

  it('sem parâmetro, vale a preferência salva', async () => {
    const tela = await abrir('/projetos?ver=todas', preferencia('publicados', 'titulo'));
    expect([tela.filtro(), tela.ordem()]).toEqual(['Publicados', 'titulo']);
    expect(tela.lives()).toEqual(['Meta']);
  });

  it('com parâmetro, a URL manda sobre a preferência (link colado e página recarregada)', async () => {
    const guardado = preferencia('publicados', 'recentes');
    const tela = await abrir('/projetos?ver=todas&filtro=todos&ordem=titulo&busca=t', guardado);
    expect([tela.filtro(), tela.ordem(), tela.busca()]).toEqual(['Todos', 'titulo', 't']);
    expect(tela.lives()).toEqual(['Abertura', 'Meta']);
  });

  it('só abrir um link não troca a preferência salva', async () => {
    const tela = await abrir('/projetos?ver=todas&filtro=publicados&ordem=titulo', preferencia('todos', 'recentes'));
    expect(tela.salva()).toEqual({ filtro: 'todos', ordem: 'recentes' });
  });

  it('valor desconhecido na URL cai na preferência', async () => {
    const tela = await abrir('/projetos?ver=todas&filtro=x&ordem=y', preferencia('publicados', 'titulo'));
    expect([tela.filtro(), tela.ordem()]).toEqual(['Publicados', 'titulo']);
  });

  it('mudar a ordem grava as duas, e não leva junto o filtro que veio do link', async () => {
    const tela = await abrir('/projetos?ver=todas&filtro=publicados', preferencia('todos', 'recentes'));
    await tela.ordenar('titulo');
    expect(tela.parametros()).toEqual({ ver: 'todas', filtro: 'publicados', ordem: 'titulo' });
    expect(tela.salva()).toEqual({ filtro: 'todos', ordem: 'titulo' });
  });

  it('mudar o filtro grava na URL e na preferência', async () => {
    const tela = await abrir('/projetos?ver=todas');
    await tela.filtrar('Publicados');
    expect(tela.parametros()).toEqual({ ver: 'todas', filtro: 'publicados' });
    expect(tela.salva()).toEqual({ filtro: 'publicados', ordem: 'recentes' });
    expect(tela.lives()).toEqual(['Meta']);
  });

  it('escolher o padrão fica escrito na URL: a preferência velha não volta por cima', async () => {
    const tela = await abrir('/projetos?ver=todas', preferencia('publicados', 'titulo'));
    await tela.filtrar('Todos');
    await tela.ordenar('recentes');
    expect([tela.filtro(), tela.ordem()]).toEqual(['Todos', 'recentes']);
    expect(tela.salva()).toEqual({ filtro: 'todos', ordem: 'recentes' });
  });

  it('o voltar desfaz cada escolha, até o que a tela mostrava ao abrir', async () => {
    const tela = await abrir('/projetos?ver=todas');
    await tela.filtrar('Publicados');
    await tela.ordenar('titulo');

    await tela.ir(-1);
    expect([tela.filtro(), tela.ordem()]).toEqual(['Publicados', 'recentes']);
    await tela.ir(-1);
    expect([tela.filtro(), tela.ordem()]).toEqual(['Todos', 'recentes']);
    await tela.ir(1);
    expect([tela.filtro(), tela.ordem()]).toEqual(['Publicados', 'recentes']);
  });

  it('a busca vai para a URL sem passo no histórico e não entra na preferência', async () => {
    const guardado = preferencia('todos', 'recentes');
    const tela = await abrir('/projetos?ver=todas', guardado, ['/projetos']);
    await tela.digitar('m');
    await tela.digitar('me');
    expect(tela.parametros()).toEqual({ ver: 'todas', busca: 'me' });
    expect(tela.lives()).toEqual(['Meta']);
    expect(tela.salva()).toEqual({ filtro: 'todos', ordem: 'recentes' });

    await tela.ir(-1);
    expect(tela.url()).toBe('/projetos');
  });

  it('apagar a busca tira o parâmetro; sem ele, a lista volta inteira', async () => {
    const tela = await abrir('/projetos?ver=todas&busca=meta');
    await tela.digitar('');
    expect(tela.parametros()).toEqual({ ver: 'todas' });
    expect(tela.lives()).toEqual(['Zelo', 'Meta', 'Abertura']);
  });
});
