import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { AvisoDoTrecho } from '../AvisoDoTrecho';

// RN-73: o vídeo de um bruto antigo, sem registro, pede conferência até ser renderizado de
// novo, mesmo depois de o operador remarcar a janela.

const SEM_AVISO = { fora_do_corte: false, video_tem_removido: false, sem_registro: false, video_sem_registro: false };
const html = (aviso: object) => renderToStaticMarkup(<AvisoDoTrecho aviso={{ ...SEM_AVISO, ...aviso }} />);

describe('o aviso do trecho', () => {
  it('pede para conferir o vídeo de origem desconhecida', () => {
    expect(html({ video_sem_registro: true })).toContain('Confira este vídeo antes de publicar.');
    expect(html({ video_sem_registro: true })).not.toContain('Confira o trecho deste short.');
    expect(html({})).toBe('');
  });

  it('sem o trecho no corte, não oferece renderizar de novo', () => {
    expect(html({ video_sem_registro: true })).toContain('Renderizar de novo resolve.');
    expect(html({ video_sem_registro: true, fora_do_corte: true })).not.toContain('Renderizar de novo resolve.');
  });

  it('do vídeo cujo trecho saiu inteiro, não manda renderizar de novo', () => {
    const inteiro = html({ video_tem_removido: true, fora_do_corte: true });
    expect(inteiro).toContain('O trecho inteiro foi removido.');
    expect(inteiro).not.toContain('renderize o short de novo');
  });
});
