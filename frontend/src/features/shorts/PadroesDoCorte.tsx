import { GanchoPadraoDoCorte } from './GanchoPadraoDoCorte';
import { LegendaDoPalcoPadrao } from './LegendaDoPalcoPadrao';
import { PalcoPadraoDoCorte } from './PalcoPadraoDoCorte';
import { SeloDosPadroes } from './SeloDosPadroes';
import type { ShortSugerido } from './shortsApi';
import { TrechosForaDoPadrao } from './TrechosForaDoPadrao';
import { useGanchoPadrao, usePalcoPadrao } from './useShortsDoCorte';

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
  const consultas = [usePalcoPadrao(corteId), useGanchoPadrao(corteId)];
  const semResposta = consultas.filter((consulta) => consulta.isError && !consulta.data);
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
      {semResposta.length > 0 && (
        <p role="alert" className="py-1.5 text-micro text-fg-2">
          Não consegui carregar os padrões.{' '}
          <button
            type="button"
            onClick={() => semResposta.forEach((consulta) => void consulta.refetch())}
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
