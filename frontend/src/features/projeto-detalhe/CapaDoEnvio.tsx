import { Miniatura } from '@/components/ui/miniatura';
import type { StatusExportCorte } from '@/types/models';
import { useCapaQueCarrega } from './PartesDaLinha';
import { useCapaDaLinha } from './useCapaDaLinha';

/**
 * A capa que será enviada ao YouTube: a atual do corte, a mesma que o envio lê (RN-51). A cópia
 * que o render deixou em `upload_ready/` não acompanha uma troca, então não serve nem de reserva.
 * A que não carrega é tentada de novo a cada releitura do status, que muda a URL.
 */
export function CapaDoEnvio({ projetoId, corte }: { projetoId: string; corte: StatusExportCorte }) {
  const { src, aoFalhar } = useCapaQueCarrega(useCapaDaLinha(projetoId, corte.thumbnail_path) ?? undefined);
  if (!src) {
    return (
      <span className="grid aspect-video w-20 flex-none place-items-center rounded-ladrilho border border-dashed border-fio-2 text-micro text-aviso">
        Sem capa
      </span>
    );
  }
  // A chave troca a `<img>` a cada URL: a que falhou não chega a aparecer quebrada.
  return <Miniatura key={src} src={src} alt={`Capa do corte ${corte.numero}`} onError={aoFalhar} className="w-20" />;
}
