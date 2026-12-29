import { GanchoPadraoDoCorte } from './GanchoPadraoDoCorte';
import { LegendaDoPalcoPadrao } from './LegendaDoPalcoPadrao';
import { useLeiturasDosPadroes } from './leiturasDosPadroes';
import { PalcoPadraoDoCorte } from './PalcoPadraoDoCorte';
import { SeloDosPadroes } from './SeloDosPadroes';
import type { ShortSugerido } from './shortsApi';
import { TrechosForaDoPadrao } from './TrechosForaDoPadrao';

interface Props {
  corteId: string;
  shorts: ShortSugerido[];
  onIrAoTrecho: (shortId: string) => void;
  /** `null` = criar um preset novo. */
  onEditarPalco: (presetId: string | null) => void;
  onEditarGancho: (presetId: string | null) => void;
}

/** O que vale para TODOS os trechos do corte, de onde vem, e quem não segue. */
export function PadroesDoCorte({ corteId, shorts, onIrAoTrecho, onEditarPalco, onEditarGancho }: Props) {
  const { falharam } = useLeiturasDosPadroes(corteId);
  const semNada = falharam.some((leitura) => leitura.data === undefined);
  // Sem trecho não há quadro da live para montar um palco em cima.
  const podeEditar = shorts.length > 0;

  return (
    <section aria-label="Padrões do corte" className="flex-none rounded-cartao border border-fio-2 bg-painel-solido px-3 py-2">
      <header className="flex items-center justify-between">
        <h2 className="text-pequeno font-bold text-fg">Padrões do corte</h2>
        <SeloDosPadroes corteId={corteId} />
      </header>
      <div className="divide-y divide-fio">
        <PalcoPadraoDoCorte corteId={corteId} podeEditar={podeEditar} onEditar={onEditarPalco} />
        <LegendaDoPalcoPadrao corteId={corteId} podeEditar={podeEditar} onEditarPalco={onEditarPalco} />
        <GanchoPadraoDoCorte corteId={corteId} onEditar={onEditarGancho} />
      </div>
      {falharam.length > 0 && (
        <p role="alert" className="py-1.5 text-micro text-fg-2">
          {semNada
            ? 'Não consegui carregar os padrões.'
            : 'Não consegui reler os padrões: o que aparece pode estar desatualizado.'}{' '}
          <button
            type="button"
            onClick={() => falharam.forEach((leitura) => void leitura.refetch())}
            className="text-iris underline decoration-fg-3 underline-offset-2 hover:decoration-current focus-visible:ring-2 focus-visible:ring-foco"
          >
            tentar de novo
          </button>
        </p>
      )}
      <TrechosForaDoPadrao corteId={corteId} shorts={shorts} onIrAoTrecho={onIrAoTrecho} />
    </section>
  );
}
