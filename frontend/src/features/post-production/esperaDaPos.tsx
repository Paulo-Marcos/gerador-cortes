import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { mensagemErro } from '@/lib/mensagemErro';
import { Icon } from '@/upgrade/Icon';

// O que a Pós mostra enquanto não tem o corte: a espera ou a falha (D-1297).

interface ConsultaComFalha {
  error: unknown;
  refetch: () => unknown;
}

/** D-1297: só quando não há nada a mostrar; uma releitura que falha não fecha a tela aberta. */
export function FalhaDaPos({ consultas }: { consultas: ConsultaComFalha[] }) {
  return (
    <EstadoDeErro
      className="min-h-[calc(100vh-3.5rem)] rounded-none"
      titulo="Não consegui abrir a Pós"
      motivo={mensagemErro(consultas[0].error, 'O backend não respondeu. Tente de novo.')}
      aoTentar={() => consultas.forEach((consulta) => void consulta.refetch())}
    />
  );
}

export function CarregandoCenas() {
  return (
    <div className="flex min-h-[calc(100vh-3.5rem)] items-center justify-center text-corpo text-fg-3">
      <Icon name="loader-2" size={20} className="mr-2 animate-spin" />
      Carregando cenas...
    </div>
  );
}
