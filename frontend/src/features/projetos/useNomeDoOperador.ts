import { useQuery } from '@tanstack/react-query';
import { api, dados } from '@/shared/api';

// D-1148 (E-069 H-15) · O dado da Biblioteca que não vem da listagem: o nome do operador.

/** A leitura do nome do operador (D-1129, `GET /api/operador`). */
export const consultaDoOperador = {
  queryKey: ['operador'] as const,
  queryFn: () => dados(api.GET('/api/operador')),
};

/** O nome do operador: "" quando ele ainda não disse (ou a rota falhou) — a saudação sai sem nome. */
export function useNomeDoOperador(): string {
  const { data } = useQuery({ ...consultaDoOperador, staleTime: 5 * 60_000 });
  return data?.nome ?? '';
}
