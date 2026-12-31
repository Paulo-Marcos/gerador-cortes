import { Button } from '@/components/ui/button';
import { usePalcoDoEscopo, type AlvoDoEstilo } from '@/features/channels/palcoDoEscopo';
import { useCanais, usePalcoDoCanalAtivo } from '@/features/channels/useChannels';
import { usePalcoDoModal } from '@/features/channels/usePalcoDoModal';

const ESPERE = 'Espere o palco carregar: o nome, o @ e os cards do preset vêm dele.';
const NAO_LIDO = 'O palco não foi lido. Use "Tentar de novo": o nome, o @ e os cards do preset vêm dele.';

/**
 * O palco do horizontal em rascunho no modal de posição. Enquanto não há palco lido, guardar um
 * preset o gravaria sem o palco, e aplicar um perderia o dele: os presets esperam.
 */
export function usePalcoDoPosicionamento(onde: {
  projetoId: string | undefined;
  corteId: string | undefined;
  alvo: AlvoDoEstilo;
  aberto: boolean;
}) {
  const palco = usePalcoDoModal({ tipo: 'horizontal', ...onde });
  const canais = useCanais();
  const doCanal = usePalcoDoCanalAtivo();
  // Sem o canal ativo, a leitura do palco nem começa; no global e no canal, o palco é o do canal.
  const outras = onde.alvo === 'global' || onde.alvo === 'canal' ? [canais, doCanal] : [canais];
  const ilegivel = palco.ilegivel || (!palco.efetivo && outras.some((leitura) => !leitura.data && leitura.isError));
  return {
    ...palco,
    ilegivel,
    /** Por que os presets esperam; `undefined` = o palco foi lido e eles estão livres. */
    espera: palco.semLeitura ? (ilegivel ? NAO_LIDO : ESPERE) : undefined,
    /** Refaz as que falharam; a do palco começa sozinha quando os canais chegam. */
    reler: () => {
      for (const leitura of outras) if (leitura.isError) void leitura.refetch();
      if (palco.ilegivel) palco.reler();
    },
  };
}

/** A leitura do palco de um nível da escada, para o atalho "Definir ▾ → preset". */
export interface LeituraDoPalco {
  ilegivel: boolean;
  /** Por que os presets que trazem palco esperam; `undefined` = o palco foi lido. */
  espera: string | undefined;
  reler: () => void;
}

/** O palco que o atalho completa em cada nível, sem abrir o modal; no global é o do canal. */
export function useLeiturasDoPalco(projetoId: string, corteId: string): Record<'corte' | 'projeto' | 'global', LeituraDoPalco> {
  const canais = useCanais();
  const doCorte = usePalcoDoEscopo('horizontal', projetoId, corteId);
  const doProjeto = usePalcoDoEscopo('horizontal', projetoId);
  const doCanal = usePalcoDoCanalAtivo();
  const ler = (palco: typeof doCorte | typeof doCanal): LeituraDoPalco => {
    // Sem os canais, a leitura do palco nem começa: a falha deles também conta.
    const falharam = palco.data ? [] : [canais, palco].filter((leitura) => !leitura.data && leitura.isError);
    const ilegivel = falharam.length > 0;
    return {
      ilegivel,
      espera: palco.data ? undefined : ilegivel ? NAO_LIDO : ESPERE,
      reler: () => falharam.forEach((leitura) => void leitura.refetch()),
    };
  };
  return { corte: ler(doCorte), projeto: ler(doProjeto), global: ler(doCanal) };
}

/** Sem isto, a leitura que falha deixaria os presets travados sem explicação nem saída. */
export function AvisoDoPalcoIlegivel({ palco }: { palco: { ilegivel: boolean; reler: () => void } }) {
  if (!palco.ilegivel) return null;
  return (
    <div className="flex items-center gap-2">
      <p role="alert" className="text-pequeno text-fg-2">Não consegui ler o palco.</p>
      <Button type="button" variant="secundario" size="pq" onClick={palco.reler}>Tentar de novo</Button>
    </div>
  );
}
