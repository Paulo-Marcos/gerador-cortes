import { mensagemErro } from '@/lib/mensagemErro';
import { usePalcoNaoLevado } from './leiturasDosPadroes';
import { useLevarPalco } from './palcoDoPreset';

/** O preset virou o padrão, mas o cabeçalho e o contorno dele não chegaram ao corte. */
export function PalcoNaoLevado({ corteId }: { corteId: string }) {
  const falha = usePalcoNaoLevado(corteId);
  const levar = useLevarPalco(corteId);
  if (!falha) return null;
  return (
    <p role="alert" className="text-micro text-erro">
      O cabeçalho e o contorno deste palco não chegaram ao corte: {mensagemErro(falha.erro, 'erro desconhecido')}{' '}
      <button
        type="button"
        onClick={() => levar.mutate(falha.palco)}
        className="text-iris underline decoration-fg-3 underline-offset-2 hover:decoration-current focus-visible:ring-2 focus-visible:ring-foco"
      >
        levar de novo
      </button>
    </p>
  );
}
