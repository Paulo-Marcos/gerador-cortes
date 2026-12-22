import { describe, expect, it } from 'vitest';
import type { ProviderIA } from '@/lib/providerIa';
import { analisarComAsDuas, avisoDaAnalise, avisoDasDuas } from '../analiseComAsDuas';

// RN-53 (#568): a IA que só confirmou cortes da outra não "trouxe 0" e ponto.

describe('o aviso da análise conta os cortes juntados', () => {
  it('com as duas IAs, da resposta da rota ao texto', async () => {
    const respostas = {
      claude: { total_cortes: 6, juntados: 0 },
      gemini: { total_cortes: 1, juntados: 5 },
    };
    const desfechos = await analisarComAsDuas(async (p: ProviderIA) => respostas[p]);
    expect(avisoDasDuas(desfechos).texto).toBe(
      'Análise com as duas IAs: Claude trouxe 6 corte(s); Gemini trouxe 1 corte(s) e juntou 5 aos da outra IA.',
    );
  });

  it('com uma IA só, na segunda análise', () => {
    expect(avisoDaAnalise('Gemini', { total_cortes: 0, juntados: 2 }).texto).toBe(
      'Análise via Gemini concluída: 0 corte(s) e juntou 2 aos da outra IA.',
    );
  });
});
