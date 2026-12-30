import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useLocation } from 'react-router-dom';
import { CHAVE_IAS_POR_ETAPA } from './iasPorEtapa';

/** RN-89: cada tela aberta confere a escolha, que pode ter mudado noutra aba. */
export function useReleituraDasIas() {
  const queryClient = useQueryClient();
  const { pathname } = useLocation();
  const lidaEm = useRef(pathname);
  useEffect(() => {
    if (lidaEm.current === pathname) return;
    lidaEm.current = pathname;
    void queryClient.invalidateQueries({ queryKey: CHAVE_IAS_POR_ETAPA });
  }, [pathname, queryClient]);
}
