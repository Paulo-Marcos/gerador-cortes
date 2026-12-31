import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// RN-92: o acerto por IA e por tipo de motivo, com o número de casos sempre ao lado.
const h = vi.hoisted(() => ({ consulta: {} as Record<string, unknown> }));
vi.mock('../useAcertoPorIa', () => ({ ACERTO_POR_IA_KEY: ['x'], useAcertoPorIa: () => h.consulta }));

import { AcertoPorIaSecao } from '../AcertoPorIaSecao';

const desenhar = () => renderToStaticMarkup(<AcertoPorIaSecao />);
const linhas = () => desenhar().split('<tr').slice(2);

beforeEach(() => {
  h.consulta = { data: undefined, isError: false, error: null, refetch: () => undefined };
});

describe('RN-92 · Acerto da nota do bruto', () => {
  it('mostra o total da IA e cada tipo, com casos, marcados e deduzidos', () => {
    h.consulta.data = {
      ias: [
        {
          ia: 'claude', casos: 11, acertos: 7, marcados: 4, porcentagem: 64,
          tipos: [{ tipo: 'repeticao', rotulo: 'Repetição que sobrou', casos: 1, acertos: 1, marcados: 0, porcentagem: null }],
        },
      ],
    };
    const [total, tipo] = linhas();
    for (const parte of ['Claude', 'Todos os motivos', '7 de 11', '64%', '>4<', '>7<']) expect(total).toContain(parte);
    for (const parte of ['Repetição que sobrou', '1 de 1', 'poucos casos']) expect(tipo).toContain(parte);
    expect(tipo).not.toContain('%');
  });

  it('sem resposta nenhuma, diz como começar', () => {
    h.consulta.data = { ias: [] };
    expect(desenhar()).toContain('Nenhum motivo com resposta ainda');
    expect(desenhar()).not.toContain('<table');
  });

  it('carregando e com erro, não afirma que está vazio', () => {
    expect(desenhar()).toContain('Carregando o acerto da IA');
    h.consulta.isError = true;
    expect(desenhar()).toContain('Não consegui carregar o acerto da IA');
    expect(desenhar()).not.toContain('Nenhum motivo');
  });
});
