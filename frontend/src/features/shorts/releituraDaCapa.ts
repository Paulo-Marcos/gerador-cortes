// RN-73: o aviso da capa vem nas listas. Quem troca a capa as relê, ou ele fica na tela.
import type { QueryClient } from '@tanstack/react-query';
import { PRONTOS_KEY } from './useShortsProntos';

export function relerAvisoDaCapa(qc: QueryClient) {
  void qc.invalidateQueries({ queryKey: ['shorts', 'corte'] });
  void qc.invalidateQueries({ queryKey: PRONTOS_KEY });
}
