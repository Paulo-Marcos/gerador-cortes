import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { arquivosRastreados } from '@/shared/qualidade/__tests__/catraca';
import { formatShortcut } from '../shortcuts';
import {
  SHORTCUTS_REGISTRY,
  assertNoShortcutConflicts,
  effectiveShortcutSpecs,
  parseKeybindingsOverlay,
  type ShortcutId,
} from '../shortcutsRegistry';

// A tela de Atalhos lista o registro inteiro e deixa reatribuir cada linha. Sete comandos
// `wb.*`, da casca antiga, seguiam lá sem ninguém que os tratasse: o operador lia, apertava
// e nada acontecia, e podia até trocar a tecla de um comando que não existe.

const FONTES = arquivosRastreados()
  .filter((c) => /\.tsx?$/.test(c) && !c.startsWith('src/shared/atalhos/'))
  .map((c) => readFileSync(c, 'utf8'));

/** Quem trata o atalho: a tela o liga pelo nome, ou tem a ação dele numa tabela id → função. */
function temQuemTrate(id: string, fontes: readonly string[] = FONTES): boolean {
  const escapado = id.replace('.', '\\.');
  const ligado = new RegExp(`shortcutFromRegistry\\(\\s*'${escapado}'`);
  const naTabela = new RegExp(`^[^/\\n]*'${escapado}':\\s*[^\\s'"]`, 'm');
  return fontes.some((f) => ligado.test(f) || naTabela.test(f));
}

describe('todo atalho anunciado tem quem o trate', () => {
  it('a busca reconhece as duas formas de ligar, e não se contenta com o nome solto', () => {
    expect(temQuemTrate('a.b', ["shortcutFromRegistry('a.b', () => x())"])).toBe(true);
    expect(temQuemTrate('a.b', ["  'a.b': () => x(),"])).toBe(true);
    expect(temQuemTrate('a.b', ["const LISTA = ['a.b'];"])).toBe(false);
    expect(temQuemTrate('a.b', ["// 'a.b': () => x()"])).toBe(false);
  });

  it('nenhuma linha da tela de Atalhos fica sem ação no código', () => {
    expect(SHORTCUTS_REGISTRY.map((s) => s.id).filter((id) => !temQuemTrate(id))).toEqual([]);
  });
});

describe('a tecla que o operador salvou para um atalho retirado', () => {
  const salvo = JSON.stringify({
    'wb.toggleQueue': { key: 'g', mod: 'ctrl+alt' },
    'bruto.fire': { key: 'h' },
  });

  it('é ignorada, sem levar junto as outras que ele salvou', () => {
    expect(parseKeybindingsOverlay(salvo)).toEqual({ 'bruto.fire': { key: 'h' } });
  });

  it('não ocupa mais a combinação: ela fica livre para outro comando', () => {
    const specs = effectiveShortcutSpecs({
      ...parseKeybindingsOverlay(salvo),
      'bruto.leitura': { key: 'g', mod: 'ctrl+alt' },
    });
    expect(() => assertNoShortcutConflicts(specs)).not.toThrow();
  });
});

describe('os textos da tela de Atalhos', () => {
  const specDe = (id: ShortcutId) => SHORTCUTS_REGISTRY.find((s) => s.id === id)!;

  it('a seta sai desenhada', () => {
    expect(formatShortcut(specDe('bruto.seekBack5s'))).toBe('←');
    expect(formatShortcut(specDe('pos.proximaCena'))).toBe('Shift+→');
    expect(formatShortcut({ key: 'ArrowUp' })).toBe('↑');
    expect(formatShortcut({ key: 'ArrowDown' })).toBe('↓');
  });

  it('o aviso de conflito também a desenha', () => {
    const repetido = { ...specDe('bruto.seekFwd5s'), key: 'ArrowLeft' };
    expect(() => assertNoShortcutConflicts([specDe('bruto.seekBack5s'), repetido])).toThrow(/← — bruto\.seekBack5s/);
  });

  it('as descrições têm acento', () => {
    // As palavras que a varredura achou, não um dicionário.
    const semAcento =
      /\b(?:avancar|proxim[oa]|inicio|ultima|alteracao|regiao|video|gravacao|decisao|automatica|esta tudo)\b/i;
    expect(SHORTCUTS_REGISTRY.map((s) => s.description).filter((d) => semAcento.test(d))).toEqual([]);
  });
});
