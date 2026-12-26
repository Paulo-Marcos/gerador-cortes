import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { EtapaDaCadeia, SituacaoDaCadeia } from '../api';
import { cadeiaPodeAndar } from '../leituraDaCadeia';
import { QuadroDaCadeia } from '../PainelDaCadeia';

// RN-75: o mapa de assuntos no painel da análise automática da live.

function cadeia(assuntos: SituacaoDaCadeia['assuntos'], trechos: EtapaDaCadeia['situacao'] = 'feita'): SituacaoDaCadeia {
  const etapa = (nome: EtapaDaCadeia['etapa'], situacao: EtapaDaCadeia['situacao']) => ({ etapa: nome, situacao, motivo: '' });
  return {
    em_curso: false,
    aguardando_a_vez: false,
    etapas: [etapa('claude', 'feita'), etapa('gemini', 'feita'), etapa('trechos', trechos)],
    trechos_feitos: 0,
    trechos_total: 0,
    pode_repetir: true,
    assuntos,
  };
}
const desenhar = (c: SituacaoDaCadeia) =>
  renderToStaticMarkup(<QuadroDaCadeia cadeia={c} repetindo={false} aoRepetir={() => {}} />);
const FALHOU = { situacao: 'falhou', motivo: 'Claude: sem login' } as const;

describe('os assuntos no painel da análise', () => {
  it('quando só o mapa falhou, diz isso, com o motivo, e não que a análise ficou incompleta', () => {
    const html = desenhar(cadeia(FALHOU));
    expect(html).toContain('Faltaram os assuntos da live');
    expect(html).toContain('Claude: sem login');
    expect(html).toContain('Repetir o que faltou');
    expect(html).not.toContain('A análise ficou incompleta');
  });

  it('com os trechos também em falta, a análise ficou incompleta', () => {
    expect(desenhar(cadeia(FALHOU, 'falhou'))).toContain('A análise ficou incompleta');
  });

  it('enquanto separa, diz que os cortes já saíram', () => {
    const html = desenhar({ ...cadeia({ situacao: 'rodando', motivo: '' }), em_curso: true, pode_repetir: false });
    expect(html).toContain('Separando os assuntos da live');
    expect(html).toContain('os cortes e os trechos já saíram');
  });

  it('continua perguntando enquanto falta o mapa, que pode sair pelo editor', () => {
    expect(cadeiaPodeAndar(cadeia(FALHOU))).toBe(true);
    expect(cadeiaPodeAndar(cadeia(undefined))).toBe(false);
  });
});
