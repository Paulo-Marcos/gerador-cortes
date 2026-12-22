import { useEffect, useMemo, useReducer } from 'react';

// A velocidade do player da Pós: Ctrl+J/K em passos (F-041) e Ctrl+U, que vai e
// volta entre 1x e a velocidade de trabalho (issue 563, o mesmo par do Bruto, D-575).

const MINIMA = 0.25;
const MAXIMA = 4;
const PASSO = 0.25;
const NORMAL = 1;
/** Antes de o operador usar outra velocidade nesta visita. */
const TRABALHO_INICIAL = 0.75;

export interface EstadoDaVelocidade {
  taxa: number;
  /** A última velocidade diferente de 1x: é para ela que o Ctrl+U volta. */
  trabalho: number;
}

export type AcaoDaVelocidade = 'diminuir' | 'aumentar' | 'alternar' | { padrao: number };

const emNormal = (taxa: number) => Math.abs(taxa - NORMAL) < 0.01;

function proximaTaxa({ taxa, trabalho }: EstadoDaVelocidade, acao: AcaoDaVelocidade): number {
  if (acao === 'diminuir') return Math.max(MINIMA, taxa - PASSO);
  if (acao === 'aumentar') return Math.min(MAXIMA, taxa + PASSO);
  if (acao === 'alternar') return emNormal(taxa) ? trabalho : NORMAL;
  return acao.padrao;
}

export function mudarVelocidade(estado: EstadoDaVelocidade, acao: AcaoDaVelocidade): EstadoDaVelocidade {
  const taxa = proximaTaxa(estado, acao);
  return { taxa, trabalho: emNormal(taxa) ? estado.trabalho : taxa };
}

export interface VelocidadeDaPos {
  taxa: number;
  diminuir: () => void;
  aumentar: () => void;
  alternar: () => void;
}

/** `padrao` vem de Ajustes (D-450) e é reaplicado quando chega da API ou muda lá. */
export function useVelocidadeDaPos(padrao: number): VelocidadeDaPos {
  const [{ taxa }, mudar] = useReducer(mudarVelocidade, padrao, (inicial) =>
    mudarVelocidade({ taxa: NORMAL, trabalho: TRABALHO_INICIAL }, { padrao: inicial }),
  );
  useEffect(() => mudar({ padrao }), [padrao]);
  const acoes = useMemo(
    () => ({
      diminuir: () => mudar('diminuir'),
      aumentar: () => mudar('aumentar'),
      alternar: () => mudar('alternar'),
    }),
    [],
  );
  return useMemo(() => ({ taxa, ...acoes }), [taxa, acoes]);
}
