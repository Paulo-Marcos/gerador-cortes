import { describe, expect, it } from 'vitest';
import type { ProviderIA } from '@/lib/providerIa';
import { analisarComAsDuas, avisoDaAnalise, avisoDasDuas } from '../analiseComAsDuas';

// D-1284: a legenda que a análise baixa de novo no fim pode vir sem fala (RN-47).
// Os cortes já foram criados: o motivo vem como aviso junto do total, não como 500.

const SEM_FALA =
  'A legenda automática do YouTube veio sem fala: 35 caracteres por minuto. ' +
  "O vídeo já está baixado: use 'Refazer transcrição' mais tarde.";

describe('avisoDaAnalise', () => {
  it('com a legenda sem fala, mostra o total e o motivo em tom de atenção', () => {
    const aviso = avisoDaAnalise('Claude', { total_cortes: 4, aviso_transcricao: SEM_FALA });

    expect(aviso.tom).toBe('warning');
    expect(aviso.texto).toContain('Análise via Claude concluída: 4 corte(s).');
    expect(aviso.texto).toContain('A transcrição dos cortes não foi refeita.');
    expect(aviso.texto).toContain('veio sem fala');
  });

  it('sem aviso, o texto de sempre em tom de sucesso', () => {
    expect(avisoDaAnalise('Gemini', { total_cortes: 2, aviso_transcricao: null })).toEqual({
      texto: 'Análise via Gemini concluída: 2 corte(s).',
      tom: 'success',
    });
  });
});

describe('análise com as duas IAs', () => {
  it('o aviso da rota chega ao desfecho', async () => {
    const desfechos = await analisarComAsDuas(async () => ({
      total_cortes: 1,
      aviso_transcricao: SEM_FALA,
    }));

    expect(desfechos.every((d) => d.ok && d.aviso === SEM_FALA)).toBe(true);
  });

  it('o mesmo motivo das duas aparece uma vez só', () => {
    const aviso = avisoDasDuas([
      { provider: 'claude', ok: true, totalCortes: 3, aviso: SEM_FALA },
      { provider: 'gemini', ok: true, totalCortes: 2, aviso: SEM_FALA },
    ]);

    expect(aviso.tom).toBe('warning');
    expect(aviso.texto.split('veio sem fala')).toHaveLength(2);
    expect(aviso.texto).toContain('Claude trouxe 3 corte(s); Gemini trouxe 2 corte(s).');
  });

  it('com as duas falhando, o tom segue sendo de erro', async () => {
    const analisar = async (provider: ProviderIA) => {
      throw new Error(`${provider} fora do ar`);
    };
    const aviso = avisoDasDuas(await analisarComAsDuas(analisar));

    expect(aviso.tom).toBe('error');
  });
});
