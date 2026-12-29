import { Icon } from '@/components/ui/icon';
import type { StatusExportCorte } from '@/types/models';

/**
 * RN-76: o vídeo foi renderizado de novo sem o trecho de onde saiu o quadro da capa do
 * TikTok. Aparece onde essa capa sobe; só avisa, quem decide é o operador.
 */
export function AvisoDaCapaDeOutroVideo({
  cortes,
}: {
  cortes: Pick<StatusExportCorte, 'numero' | 'capa_tiktok_fora_do_video'>[];
}) {
  const deFora = cortes.filter((corte) => corte.capa_tiktok_fora_do_video).map((corte) => `#${corte.numero}`);
  if (deFora.length === 0) return null;
  const um = deFora.length === 1;
  return (
    <p role="status" className="flex items-start gap-1.5 text-pequeno text-aviso">
      <Icon name="triangle-alert" className="mt-0.5 shrink-0" />
      <span>
        {um ? 'A capa do TikTok do corte' : 'As capas do TikTok dos cortes'} {deFora.join(', ')}{' '}
        {um ? 'é um quadro que não está' : 'são quadros que não estão'} mais no vídeo. Para trocar, abra os metadados
        do corte.
      </span>
    </p>
  );
}

/** O mesmo aviso na linha do corte, que já diz qual ele é. */
export function CapaDeOutroVideoNaLinha() {
  return (
    <span className="inline-flex w-full items-start gap-1.5 text-micro text-aviso">
      <Icon name="triangle-alert" className="mt-0.5 shrink-0" />
      A capa do TikTok é um quadro que não está mais no vídeo.
    </span>
  );
}
