import { describe, expect, it } from 'vitest';
import { acaoDaTecla } from '@/upgrade/teclasDaCasca';
import { SHORTCUTS_REGISTRY, assertNoShortcutConflicts, shortcutCombo, shortcutsForScreen } from '../shortcutsRegistry';

// Issue 563: o Pós não respondia ao Ctrl+U (o atalho só existia com `screen: 'bruto'`) e ganhou
// cena anterior/próxima e o modo foco. Tudo listado no registro, sem colidir com a tela.

const combo = (id: string) => {
  const spec = shortcutsForScreen('pos').find((s) => s.id === id);
  return spec && shortcutCombo(spec);
};

describe('os atalhos da Pós no registro', () => {
  it.each([
    ['pos.alternarVelocidade', 'Ctrl+U'],
    ['pos.cenaAnterior', 'Shift+ARROWLEFT'],
    ['pos.proximaCena', 'Shift+ARROWRIGHT'],
    ['pos.modoFoco', 'Shift+F'],
    ['pos.toggleRemotion', 'Ctrl+Alt+R'],
  ])('%s é %s e aparece na tela da Pós', (id, tecla) => {
    expect(combo(id)).toBe(tecla);
  });

  it('Ctrl+U e Shift+F são as mesmas teclas do Bruto', () => {
    const tecla = (id: string) => shortcutCombo(SHORTCUTS_REGISTRY.find((s) => s.id === id)!);
    expect(tecla('pos.alternarVelocidade')).toBe(tecla('bruto.alternarVelocidade'));
    expect(tecla('pos.modoFoco')).toBe(tecla('bruto.modoFoco'));
  });

  it('nenhum colide com outro que esteja ativo na mesma tela', () => {
    expect(() => assertNoShortcutConflicts()).not.toThrow();
  });

  // J e K trocam de corte pela casca e não estão no registro: o detector não os vê.
  it('nenhum atalho da Pós usa tecla nua que a casca já trata', () => {
    const base = { meta: false, ctrl: false, alt: false, digitando: false, focoEmDecisao: false, overlayAberto: false, jaTratado: false, primarioDisponivel: true };
    const nuas = SHORTCUTS_REGISTRY.filter((s) => s.screen.startsWith('pos') && (!s.mod || s.mod === 'shift'));
    expect(nuas.length).toBeGreaterThan(0);
    for (const s of nuas) expect(acaoDaTecla({ ...base, tecla: s.key }), s.id).toBeNull();
  });
});
