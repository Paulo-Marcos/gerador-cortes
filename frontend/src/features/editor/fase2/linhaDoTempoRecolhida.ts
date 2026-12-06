import { useCallback, useState } from 'react';

// D-1274: a linha do tempo da Pós pode sair do caminho da prévia. Como a coluna
// de trechos do editor (D-610), a escolha é de quem usa e fica lembrada entre
// visitas e cortes; sem `localStorage`, vale só nesta visita.

export const LINHA_DO_TEMPO_RECOLHIDA_KEY = 'pos-linha-do-tempo-recolhida';

export function lerRecolhida(armazenado: string | null): boolean {
  return armazenado === '1';
}

/** O estado depois de alternar, já guardado ("1" recolhida, "0" aberta). Sem onde guardar, alterna mesmo assim. */
export function proximaRecolhida(atual: boolean, guardar: (valor: string) => void): boolean {
  const proxima = !atual;
  try {
    guardar(proxima ? '1' : '0');
  } catch {
    // sem localStorage vale só nesta visita
  }
  return proxima;
}

export function useLinhaDoTempoRecolhida(): [boolean, () => void] {
  const [recolhida, setRecolhida] = useState(() => {
    try {
      return lerRecolhida(window.localStorage.getItem(LINHA_DO_TEMPO_RECOLHIDA_KEY));
    } catch {
      return false;
    }
  });
  // A gravação fica fora do updater do setState: ele deve ser puro (o React pode chamá-lo duas vezes).
  const alternar = useCallback(() => {
    setRecolhida(proximaRecolhida(recolhida, (valor) => window.localStorage.setItem(LINHA_DO_TEMPO_RECOLHIDA_KEY, valor)));
  }, [recolhida]);
  return [recolhida, alternar];
}
