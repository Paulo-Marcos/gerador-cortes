import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { semCreditoNasLeituras } from '@/features/metadata/useMetadadosDosCortes';
import { metadataKey } from '@/features/metadata/useMetadataCard';
import { AvisoDoVideoMontado } from '@/features/projetos/AvisoDoVideoMontado';
import type { Corte, MetadadoCorte, Projeto } from '@/types/models';
import { AvisoDaMontagem } from '../AvisoDaMontagem';

// RN-71: o aviso de crédito à mão diz o que falta, e some quando não falta nada.

const montado = (sem_correcao: string[] = []) => ({ tema_id: 't1', sem_correcao });
const meta = (corte_id: string, lives_sem_credito?: string[]) => ({ corte_id, lives_sem_credito }) as MetadadoCorte;
const html = (semCredito: string[] | null | undefined, sem_correcao: string[] = []) =>
  renderToStaticMarkup(
    <MemoryRouter>
      <AvisoDoVideoMontado montado={montado(sem_correcao)} conferirAWebcam semCredito={semCredito} />
    </MemoryRouter>,
  );
const naLive = (status: Projeto['status'], metadados: MetadadoCorte[], sem_correcao: string[] = [], riscados: string[] = []) => {
  const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  metadados.forEach((m) => qc.setQueryData(metadataKey(m.corte_id), m));
  const cortes = metadados.map(({ corte_id: id }) => ({ id, status: riscados.includes(id) ? 'rejeitado' : 'aprovado' }) as Corte);
  const projeto = { status, video_montado: montado(sem_correcao) } as Projeto;
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <MemoryRouter><AvisoDaMontagem projeto={projeto} cortes={cortes} /></MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('o aviso do crédito das lives', () => {
  it('nomeia só as lives que a descrição não credita', () => {
    const texto = html(['Platão (28/11/2026)', 'Ética']);
    expect(texto).toContain('Falta na descrição o link de: Platão (28/11/2026); Ética.');
    expect(texto).toContain('Ver o roteiro');
    expect(texto).not.toContain('sem o crédito delas');
  });

  it('some quando todas estão creditadas, e fica só com a webcam se for o caso', () => {
    expect(html([])).toBe('');
    expect(html([], ['a'])).toContain('confira se a boca bate com a voz');
    expect(html([], ['a'])).not.toMatch(/crédito|Falta na descrição/);
  });

  it('sem saber o que falta, avisa', () => {
    expect(html(null)).toContain('sem o crédito delas');
  });

  it('em Cortes da live soma os cortes, sem repetir a live', () => {
    expect(naLive('pronto', [meta('c1', ['A']), meta('c2', ['A', 'B'])])).toContain('o link de: A; B.');
    expect(naLive('pronto', [meta('c1', [])])).toBe('');
  });

  it('o corte riscado não vai ao ar, e a descrição dele não pede nada', () => {
    const texto = naLive('pronto', [meta('c1', ['A']), meta('c2', ['B'])], [], ['c2']);
    expect(texto).toContain('o link de: A.');
    expect(naLive('pronto', [meta('c2', ['B'])], [], ['c2'])).toBe('');
  });

  it('enquanto monta ou se falhou, não fala de descrição nem de webcam', () => {
    expect(naLive('baixando', [], ['a'])).toBe('');
    expect(naLive('erro', [], ['a'])).toBe('');
  });

  it('o metadado que ainda não chegou não acusa falta; o que falhou é "não se sabe"', () => {
    const leitura = (data?: MetadadoCorte, isError = false) => ({ data, isError });
    expect(semCreditoNasLeituras([leitura()])).toEqual([]);
    expect(semCreditoNasLeituras([leitura(meta('c1'))])).toBeNull();
    expect(semCreditoNasLeituras([leitura(meta('c1', [])), leitura(undefined, true)])).toBeNull();
    // Falhou ao reler, mas a leitura anterior ainda vale.
    expect(semCreditoNasLeituras([leitura(meta('c1', ['A']), true)])).toEqual(['A']);
  });
});
