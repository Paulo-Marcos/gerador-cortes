// RN-86: a seção de horários com a sugestão de cada rede. A busca mora aqui, e não na seção,
// porque a sugestão é um extra: se ela falhar, os horários continuam editáveis.
import { useQuery } from '@tanstack/react-query';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { mensagemErro } from '@/lib/mensagemErro';
import { sugestoesApi } from './api/sugestoes';
import { EscalonamentoSection } from './EscalonamentoSection';
import { SUGESTOES_KEY } from './useEscalonamento';

export function HorariosComSugestoes() {
  const query = useQuery({ queryKey: SUGESTOES_KEY, queryFn: sugestoesApi.ver });
  return (
    <>
      {query.isError && (
        <EstadoDeErro
          className="p-5"
          titulo="Não consegui carregar as sugestões de horário"
          motivo={mensagemErro(query.error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void query.refetch()}
        />
      )}
      {/* Na falha, a resposta guardada pode ser a de outro canal. */}
      <EscalonamentoSection sugestoes={query.isError ? undefined : query.data?.destinos} />
    </>
  );
}
