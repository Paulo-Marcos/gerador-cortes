// RN-58: a legenda deste vídeo está no tempo da voz? O selo, o porquê e o que fazer.
import { Button } from '@/components/ui/button';
import { mensagemErro } from '@/lib/mensagemErro';
import { SeloDeEstado } from '@/upgrade/SeloDeEstado';
import { estaEsperando, jaConferida, lerConferencia } from './conferenciaDaLegenda';
import { useConferencias, usePedirConferencia } from './useConferenciaDaLegenda';

export function SeloDaLegenda({ shortId }: { shortId: string }) {
  const { data, isPending, isError, error } = useConferencias();
  const pedir = usePedirConferencia();

  if (isPending) return <p className="text-micro text-fg-2">Lendo a conferência da legenda…</p>;
  if (isError && !data) {
    return (
      <p className="text-micro text-aviso">
        {mensagemErro(error, 'Não consegui ler a conferência da legenda.')}
      </p>
    );
  }

  const conferencia = data.shorts.find((s) => s.short_id === shortId);
  const leitura = lerConferencia(conferencia);
  return (
    <div className="flex flex-col items-start gap-1">
      <SeloDeEstado tom={leitura.tom}>{leitura.selo}</SeloDeEstado>
      <p className="text-micro leading-snug text-fg-2">{leitura.explicacao}</p>
      {leitura.oQueFazer && <p className="text-micro font-semibold leading-snug text-fg">{leitura.oQueFazer}</p>}
      {!estaEsperando(conferencia) && (
        <Button size="pq" variant="fantasma" disabled={pedir.isPending} onClick={() => pedir.mutate([shortId])}>
          {jaConferida(conferencia) ? 'Conferir a legenda de novo' : 'Conferir a legenda'}
        </Button>
      )}
      {pedir.isError && (
        <p className="text-micro text-aviso">{mensagemErro(pedir.error, 'Não consegui pedir a conferência.')}</p>
      )}
    </div>
  );
}
