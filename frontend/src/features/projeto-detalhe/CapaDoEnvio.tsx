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
  const capas = capasDoEnvio(projetoId, corte);
  const versao = `${corte.thumbnail_path}|${corte.video_pronto}`;
  const [tentativa, setTentativa] = useState({ versao, lidoEm, falhas: 0 });
  // A capa pode ficar pronta com a janela aberta. Recomeça quando o corte muda; e, se nenhuma
  // carregou e o corte diz ter capa, a cada releitura do status. Com capa à vista, não pisca.
  const mudou = tentativa.versao !== versao;
  const semNenhuma = tentativa.falhas >= capas.length && Boolean(corte.thumbnail_path);
  if (mudou || (semNenhuma && tentativa.lidoEm !== lidoEm)) setTentativa({ versao, lidoEm, falhas: 0 });
  const src = comVersao(capas[tentativa.falhas] ?? null, lidoEm);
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
      onError={() => setTentativa((t) => ({ ...t, lidoEm, falhas: t.falhas + 1 }))}
      className="w-20"
    />
  );
}
