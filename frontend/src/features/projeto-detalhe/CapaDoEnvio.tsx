import { useState } from 'react';
import { Miniatura } from '@/components/ui/miniatura';
import { useHoraDaLeitura } from '@/hooks/useHoraDaLeitura';
import { comVersao, resolveThumbUrl } from '@/lib/api';
import { exportStatusKey } from '@/shared/chavesDeCache';
import type { StatusExportCorte } from '@/types/models';

/**
 * Onde procurar a capa que vai ao YouTube, na mesma ordem do envio (`YouTubeService.upload_video`):
 * a cópia que o render final deixou no pacote e, sem ela, a capa dos metadados. A do pacote não
 * acompanha uma capa trocada depois do render, e é ela que sobe: mostrar a outra seria prometer
 * uma imagem e publicar a antiga.
 */
export function capasDoEnvio(projetoId: string, corte: StatusExportCorte): string[] {
  const doPacote = ['jpg', 'png', 'webp'].map((ext) => `cortes/${corte.corte_id}/upload_ready/thumbnail.${ext}`);
  return [...doPacote, corte.thumbnail_path]
    .map((caminho) => resolveThumbUrl(projetoId, caminho))
    .filter((url): url is string => Boolean(url));
}

/** A capa que será enviada; se nenhuma carrega, diz isso em texto. */
export function CapaDoEnvio({ projetoId, corte }: { projetoId: string; corte: StatusExportCorte }) {
  const lidoEm = useHoraDaLeitura(exportStatusKey(projetoId));
  const [falhas, setFalhas] = useState(0);
  const src = comVersao(capasDoEnvio(projetoId, corte)[falhas] ?? null, lidoEm);
  if (!src) {
    return (
      <span className="grid aspect-video w-20 flex-none place-items-center rounded-ladrilho border border-dashed border-fio-2 text-micro text-aviso">
        Sem capa
      </span>
    );
  }
  return (
    // A chave troca a `<img>` a cada tentativa: a que falhou não chega a aparecer quebrada.
    <Miniatura
      key={src}
      src={src}
      alt={`Capa do corte ${corte.numero}`}
      onError={() => setFalhas((n) => n + 1)}
      className="w-20"
    />
  );
}
