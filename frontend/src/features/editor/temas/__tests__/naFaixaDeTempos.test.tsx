import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { BrutoContextStrip } from '../../fase1/BrutoContextStrip';

// RN-60: onde o "Guardar para um tema" mora, e o que a faixa de tempos não pode perder.

const foco = vi.hoisted(() => ({ ativo: false }));
vi.mock('@/upgrade/useModoFoco', () => ({ useModoFocoAtivo: () => foco.ativo, alternarModoFoco: () => {} }));

const faixa = (intervaloAberto = false) =>
  renderToStaticMarkup(
    <BrutoContextStrip
      currentTime={630.25}
      inicioSeg={600}
      durSeg={120}
      liquidoSeg={110}
      inicioHms="00:10:00"
      fimHms="00:12:00"
      intervaloAberto={intervaloAberto}
      onToggleIntervalo={() => {}}
      onAplicarIntervalo={() => {}}
      guardarParaTema={<button type="button">Guardar para um tema</button>}
    />,
  );

describe('Guardar para um tema na faixa de tempos', () => {
  it('fica depois do "Início do próximo": o painel abre sobre as abas, não sobre o player', () => {
    const html = faixa();
    expect(html.indexOf('Guardar para um tema')).toBeGreaterThan(html.indexOf('Início do próximo'));
  });

  it('com o editor de intervalo aberto, os dois tempos do corte seguem lá e a faixa quebra a linha', () => {
    const html = faixa(true);
    for (const rotulo of ['Início do intervalo', 'Fim do intervalo', 'Usar tempo atual no início', 'Usar tempo atual no fim']) {
      expect(html).toContain(`aria-label="${rotulo}"`);
    }
    expect(html).toContain('value="00:10:00"');
    expect(html).toContain('value="00:12:00"');
    expect(html).toContain('flex-wrap');
    // Na segunda linha, o botão continua à direita.
    expect(html).toMatch(/ml-auto[^>]*><button type="button">Guardar para um tema/);
  });

  it('no modo foco sai junto com a faixa', () => {
    foco.ativo = true;
    expect(faixa()).not.toContain('Guardar para um tema');
    foco.ativo = false;
  });
});
