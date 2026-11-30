import { describe, expect, it } from 'vitest';
import { cortesDoMapa as mapaDoEditor } from '@/features/editor/mapaDoEditor';
import type { Corte } from '@/types/models';
import { cortesDoMapa as mapaDaBiblioteca } from '../regrasDaBiblioteca';

// D-1223 (decisão do dono): "Pronto" no mapa do Editor e da Biblioteca é de quem tem o vídeo
// final OU já está publicado, como em Cortes da live. Sem isso, a limpeza depois de publicar
// fazia o corte no ar "voltar" a Aprovado.

const NO_AR = 'https://youtu.be/abc';

const corteDe = (status: Corte['status'], youtube_url_publicado: string, is_pos_producao = 0) =>
  ({
    id: 'c1',
    numero: 1,
    titulo_proposto: 'Corte',
    status,
    is_pos_producao,
    youtube_url_publicado,
    inicio_seg: 0,
    fim_seg: 60,
  }) as unknown as Corte;

const MAPAS = [
  ['Editor', (c: Corte) => mapaDoEditor([c], () => '/')[0].estado],
  ['Biblioteca', (c: Corte) => mapaDaBiblioteca([c], 'p1')[0].estado],
] as const;

describe.each(MAPAS)('D-1223 · a palavra do corte publicado no mapa: %s', (_nome, ler) => {
  it.each(['aprovado', 'processado', 'proposto'] as const)(
    'publicado sem vídeo final (%s) diz Pronto',
    (status) => {
      expect(ler(corteDe(status, NO_AR))).toBe('pronto');
    },
  );

  it('sem publicação e sem vídeo final segue Aprovado', () => {
    expect(ler(corteDe('processado', ''))).toBe('aprovado');
  });

  it('sem publicação, o vídeo final basta para Pronto', () => {
    expect(ler(corteDe('processado', '', 1))).toBe('pronto');
  });

  it('riscado que nunca subiu segue riscado', () => {
    expect(ler(corteDe('rejeitado', '', 1))).toBe('riscado');
  });
});
