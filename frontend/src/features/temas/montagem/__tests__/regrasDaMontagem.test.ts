import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { criarFilaDeGravacao, type EstadoDaGravacao } from '../filaDeGravacao';
import { duracaoTotal, escolhasDosItens, itemDaPassagem, moverItem, passagensParaEscolher } from '../regrasDaMontagem';

// RN-66: as contas da montagem e a gravação sozinha, sem tela.

const passagem = (id: string, inicio: number, campos: Partial<PassagemComOrigem> = {}): PassagemComOrigem => ({
  id, tema: 'Platão', tema_id: 't1', inicio_seg: inicio, fim_seg: inicio + 10, fala: id, anotacao: '',
  url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020', ...campos,
});

describe('a lista do vídeo', () => {
  it('leva a passagem de um lugar a outro sem mexer na lista de antes', () => {
    const lista = ['a', 'b', 'c'];
    expect(moverItem(lista, 0, 2)).toEqual(['b', 'c', 'a']);
    expect(moverItem(lista, 2, 0)).toEqual(['c', 'a', 'b']);
    expect(lista).toEqual(['a', 'b', 'c']);
  });

  it('oferece só o que é do tema e não está no vídeo, pelo pedaço e não pelo id', () => {
    const doVideo = [itemDaPassagem(passagem('a', 0))];
    const todas = [passagem('a-de-novo', 0), passagem('b', 20), passagem('c', 40, { tema_id: 't2' })];
    expect(passagensParaEscolher(todas, 't1', doVideo).map((p) => p.id)).toEqual(['b']);
  });

  it('soma o que cada cartão mostra', () => {
    // 1.9 → 3.1 aparece como 0:02.
    expect(duracaoTotal([{ url_da_live: '', inicio_seg: 1.9, fim_seg: 3.1 }, itemDaPassagem(passagem('a', 0))])).toBe(12);
  });

  it('manda só a escolha: a cópia da passagem é do backend', () => {
    expect(escolhasDosItens([{ ...itemDaPassagem(passagem('a', 0)), pergunta: 'Por quê?', papel: 'abertura' }])).toEqual([
      { passagem_id: 'a', pergunta: 'Por quê?', papel: 'abertura' },
    ]);
  });
});

describe('a gravação', () => {
  let estados: string[];
  let enviados: string[];
  let responder: Array<{ ok: () => void; falhar: () => void }>;
  const aoMudar = (e: EstadoDaGravacao) => estados.push(e.situacao);
  const enviar = (valor: string) => {
    enviados.push(valor);
    return new Promise<void>((ok, falhar) => responder.push({ ok, falhar: () => falhar(new Error('caiu')) }));
  };
  const passar = (ms: number) => vi.advanceTimersByTimeAsync(ms);

  beforeEach(() => {
    vi.useFakeTimers();
    estados = [];
    enviados = [];
    responder = [];
  });
  afterEach(() => vi.useRealTimers());

  it('junta as mudanças seguidas num envio só, do estado mais novo', async () => {
    const fila = criarFilaDeGravacao({ enviar, aoMudar, espera: 100 });
    fila.agendar('a');
    await passar(60);
    fila.agendar('ab');
    await passar(60);
    expect(enviados).toEqual([]);
    await passar(60);
    expect(enviados).toEqual(['ab']);
    expect(estados.at(-1)).toBe('salvando');
    responder[0].ok();
    await passar(0);
    expect(estados.at(-1)).toBe('salvo');
  });

  it('nunca tem dois envios ao mesmo tempo, e o que mudou no meio vai depois', async () => {
    const fila = criarFilaDeGravacao({ enviar, aoMudar, espera: 100 });
    fila.agendar('um');
    await passar(100);
    fila.agendar('dois');
    await passar(500);
    expect(enviados).toEqual(['um']);
    responder[0].ok();
    await passar(0);
    expect(enviados).toEqual(['um', 'dois']);
    expect(estados).not.toContain('salvo');
    responder[1].ok();
    await passar(0);
    expect(estados.at(-1)).toBe('salvo');
  });

  it('na falha não perde a mudança: tentar de novo manda a mesma', async () => {
    const fila = criarFilaDeGravacao({ enviar, aoMudar, espera: 100 });
    fila.agendar('um');
    await passar(100);
    responder[0].falhar();
    await passar(0);
    expect(estados.at(-1)).toBe('falhou');
    const deNovo = fila.gravarJa();
    expect(enviados).toEqual(['um', 'um']);
    responder[1].ok();
    await deNovo;
    expect(estados.at(-1)).toBe('salvo');
  });

  it('gravar já não espera o relógio, e avisa quem pediu se falhar', async () => {
    const fila = criarFilaDeGravacao({ enviar, aoMudar, espera: 100 });
    fila.agendar('um');
    const gravando = fila.gravarJa();
    expect(enviados).toEqual(['um']);
    responder[0].falhar();
    await expect(gravando).rejects.toThrow('caiu');
    // O relógio de antes não manda de novo sozinho.
    await passar(500);
    expect(enviados).toEqual(['um']);
  });
});
