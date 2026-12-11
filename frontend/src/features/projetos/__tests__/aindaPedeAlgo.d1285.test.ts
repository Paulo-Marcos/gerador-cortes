import { describe, expect, it } from 'vitest';
import { FILTERS, type FilterKey } from '../bibliotecaFiltros';
import { aindaPedeAlgo } from '../limpezaDoProjeto';
import { projeto } from './fixtures/projetoDaSala';

// D-1285: "a live ainda pede algo" é uma regra só. O que o cabeçalho conta tem de caber,
// sem sobra e sem repetir, nos chips "Não limpos" e "Limpos com pendência".

const SIM_NAO = [false, true];
const LIVES = SIM_NAO.flatMap((arquivos_limpos) =>
  SIM_NAO.flatMap((rebaixando_video) =>
    [0, 2].map((fires_pendentes) => projeto({ arquivos_limpos, rebaixando_video, fires_pendentes })),
  ),
);

const doChip = (chave: FilterKey) => LIVES.filter(FILTERS.find((f) => f.key === chave)!.matches);

describe('D-1285 · o cabeçalho e os chips contam as mesmas lives', () => {
  const naoLimpos = doChip('nao_limpos');
  const comPendencia = doChip('limpos_com_pendencia');

  it('o total do cabeçalho é a soma dos dois chips', () => {
    expect(LIVES.filter(aindaPedeAlgo)).toHaveLength(naoLimpos.length + comPendencia.length);
    expect(new Set([...naoLimpos, ...comPendencia])).toEqual(new Set(LIVES.filter(aindaPedeAlgo)));
  });

  it('os dois chips não se sobrepõem', () => {
    expect(naoLimpos.filter((p) => comPendencia.includes(p))).toEqual([]);
  });

  it('a limpa sem Fire pendente e sem download é a única que não pede nada', () => {
    const quietas = LIVES.filter((p) => !aindaPedeAlgo(p));
    expect(quietas).toHaveLength(1);
    expect(quietas[0]).toMatchObject({ arquivos_limpos: true, rebaixando_video: false, fires_pendentes: 0 });
  });
});
