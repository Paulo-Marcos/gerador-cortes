import { palcoQueVale } from './leiturasDosPadroes';
import { useUsarOsDoPalcoHerdado } from './palcoAcimaDoCorte';
import type { PalcoPadrao } from './shortsApi';

/** O corte herda o palco, mas guarda nome, @ ou contorno dele: sem dizer, o herdado parece errado. */
export function AjustesPorCimaDoPalco({ corteId, palco }: { corteId: string; palco: PalcoPadrao }) {
  const { gravacao, pronto } = useUsarOsDoPalcoHerdado(corteId);
  const { origem } = palcoQueVale(palco);
  if (!palco.ajustes_do_corte || (origem !== 'live' && origem !== 'canal')) return null;
  return (
    <p>
      Este corte tem nome, @ ou contorno próprios por cima deste palco.{' '}
      <button
        type="button"
        disabled={gravacao.isPending || !pronto}
        onClick={() => gravacao.mutate()}
        className="text-iris underline decoration-fg-3 underline-offset-2 hover:decoration-current focus-visible:ring-2 focus-visible:ring-foco disabled:opacity-45"
      >
        usar os do palco
      </button>
    </p>
  );
}
