import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { formatarDataLive } from '../utils';

// D-1296 · O banco guarda o instante da live em UTC (`ingestao.py`, `lives_do_canal.py`). A tela
// só rearrumava os dígitos: a live das 21h30 de 9/12 aparecia como 10/12 às 00h30.

beforeEach(() => void vi.stubEnv('TZ', 'America/Sao_Paulo'));
afterEach(() => void vi.unstubAllEnvs());

describe('a data da live no fuso do computador', () => {
  it('com hora, converte de UTC: a live da noite continua no dia em que aconteceu', () => {
    expect(formatarDataLive('20261210003000')).toBe('09/12/2026 21:30');
    expect(formatarDataLive('20261209150500')).toBe('09/12/2026 12:05');
    expect(formatarDataLive('20270101020000')).toBe('31/12/2026 23:00');
  });

  it('segue o fuso de quem está usando, e não um fixo', () => {
    vi.stubEnv('TZ', 'UTC');
    expect(formatarDataLive('20261210003000')).toBe('10/12/2026 00:30');
  });

  it('só com o dia não há o que converter', () => {
    expect(formatarDataLive('20261210')).toBe('10/12/2026');
  });

  it('vazia ou ilegível, não inventa data', () => {
    expect(formatarDataLive('')).toBe('');
    expect(formatarDataLive('sem data')).toBe('');
  });
});
