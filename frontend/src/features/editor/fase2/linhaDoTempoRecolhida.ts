import { useCallback, useState } from 'react';

// D-1274: a linha do tempo da Pós pode sair do caminho da prévia. Como a coluna
// de trechos do editor (D-610), a escolha é de quem usa e fica lembrada entre
// visitas e cortes; sem `localStorage`, vale só nesta visita.

export const LINHA_DO_TEMPO_RECOLHIDA_KEY = 'pos-linha-do-tempo-recolhida';

export function lerRecolhida(armazenado: string | null): boolean {
  return armazenado === '1';
}

export function useLinhaDoTempoRecolhida(): [boolean, () => void] {
  const [recolhida, setRecolhida] = useState(() => {
    try {
      return lerRecolhida(window.localStorage.getItem(LINHA_DO_TEMPO_RECOLHIDA_KEY));
    } catch {
      return false;
    }
  });
  const alternar = useCallback(() => {
    setRecolhida((atual) => {
      try {
        window.localStorage.setItem(LINHA_DO_TEMPO_RECOLHIDA_KEY, atual ? '0' : '1');
      } catch {
        // sem localStorage vale só nesta visita
      }
      return !atual;
    });
  }, []);
  return [recolhida, alternar];
}
