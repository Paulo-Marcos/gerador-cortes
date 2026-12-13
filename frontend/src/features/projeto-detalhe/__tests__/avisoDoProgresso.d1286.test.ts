import { describe, expect, it } from 'vitest';
import { avisoDoRefazerTranscricao, textosDoProgresso } from '../avisoDoProgresso';

// D-1286 (RN-49): a barra "Transcrevendo" pode ser a transcrição no computador, que
// leva dezenas de minutos e baixa o modelo na primeira vez. Sem o motivo, parece travada.

describe('textosDoProgresso', () => {
  it('a transcrição no computador mostra o motivo que o backend mandou', () => {
    const mensagem = 'O YouTube bloqueou o download da legenda (HTTP 429). Transcrevendo o áudio no computador.';

    expect(textosDoProgresso({ status: 'transcrevendo', progresso: 12, mensagem })).toEqual({
      titulo: 'Transcrevendo',
      detalhe: mensagem,
    });
  });

  it('controle: o download do vídeo segue só com o título', () => {
    expect(textosDoProgresso({ status: 'baixando', progresso: 40 })).toEqual({ titulo: 'Baixando vídeo' });
  });
});

describe('avisoDoRefazerTranscricao', () => {
  it('quando a transcrição seguiu no computador, o aviso é a mensagem do backend', () => {
    const resposta = {
      message: 'O YouTube bloqueou o download da legenda. Comecei a transcrever o áudio no computador.',
      total_cortes_sincronizados: 0,
      transcrevendo_no_computador: true,
    };

    expect(avisoDoRefazerTranscricao(resposta)).toBe(resposta.message);
  });

  it('controle: a legenda baixada diz quantos cortes foram ressincronizados', () => {
    const resposta = {
      message: 'Transcrição atualizada com sucesso.',
      total_cortes_sincronizados: 3,
      transcrevendo_no_computador: false,
    };

    expect(avisoDoRefazerTranscricao(resposta)).toBe('Transcrição baixada de novo. 3 cortes ressincronizados.');
  });
});
