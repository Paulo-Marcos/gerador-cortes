import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { AvisoDoTrecho, lerAvisoDoTrecho } from '../AvisoDoTrecho';

// RN-73: a prévia e a capa são arquivos guardados; a tela diz quando mostram o que já saiu.

const SEM_AVISO = { fora_do_corte: false, video_tem_removido: false, sem_registro: false, video_sem_registro: false };

describe('o aviso da prévia e o da capa', () => {
  it('a prévia com trecho removido pede para ser refeita', () => {
    const html = renderToStaticMarkup(<AvisoDoTrecho aviso={{ ...SEM_AVISO, previa_tem_removido: true }} />);
    expect(html).toContain('Esta prévia ainda mostra um trecho que saiu do corte.');
    expect(html).toContain('Refaça a prévia');
  });

  it('sem trecho para renderizar, não manda refazer a prévia', () => {
    const avisos = lerAvisoDoTrecho({ ...SEM_AVISO, fora_do_corte: true, previa_tem_removido: true });
    expect(avisos.map((a) => a.titulo)).toHaveLength(2);
    expect(avisos.map((a) => a.explicacao).join()).not.toContain('Refaça');
  });

  it('a capa de um quadro que saiu pede outro, na lista que o lote também usa', () => {
    const avisos = lerAvisoDoTrecho({ ...SEM_AVISO, capa_fora_do_video: true });
    expect(avisos).toHaveLength(1);
    expect(avisos[0].titulo).toBe('A capa é um quadro que não está mais no vídeo.');
  });
});
