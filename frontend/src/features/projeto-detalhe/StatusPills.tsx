import type { StatusExportCorte } from '@/types/models';
import { estaAgendado } from '@/lib/statusDoCorte';
import type { IconName } from '@/upgrade/Icon';

interface PillSpec {
  icone: IconName;
  label: string;
  done: boolean;
  hint: string;
}

function hintDoYoutube(corte: StatusExportCorte): string {
  if (corte.youtube_url_publicado && !estaAgendado(corte)) return 'Publicado no YouTube';
  return corte.youtube_scheduled_at ? 'Agendado no YouTube' : 'Ainda nao publicado';
}

// D-746: a ordem é a do fluxo — Thumb e Meta são pré-requisitos do YouTube.
// Com o YouTube antes delas, um corte renderizado e sem capa apontava
// "YouTube" como próxima etapa, uma instrução errada.
export function buildStatusPills(corte: StatusExportCorte): PillSpec[] {
  return [
    {
      label: 'Bruto',
      icone: 'scissors',
      done: corte.raw_pronto,
      hint: 'Recorte bruto exportado',
    },
    {
      label: 'Cenas',
      icone: 'clapperboard',
      done: Boolean(corte.cenas_validadas),
      hint: corte.cenas_validadas
        ? 'Cenas Remotion validadas pelo editor'
        : corte.cenas_geradas
          ? 'Cenas geradas, aguardando validacao'
          : 'Sem cenas Remotion ainda',
    },
    {
      label: 'Graded',
      icone: 'palette',
      done: corte.grade_pronta,
      hint: 'Fase 1 do render final concluída (clip_graded.mp4)',
    },
    {
      label: 'Overlays',
      icone: 'sparkles',
      done: Boolean(corte.overlays_prontos),
      hint: 'Fase 2 do render final concluída (overlays Remotion)',
    },
    {
      label: 'Final',
      icone: 'film',
      done: corte.video_pronto,
      hint: 'Render final completo (upload_ready/video.mp4)',
    },
    {
      label: 'Thumb',
      icone: 'image',
      done: corte.thumbnail_pronta,
      hint: 'Thumbnail gerada',
    },
    {
      label: 'Meta',
      icone: 'tags',
      done: corte.metadados_completos,
      hint: 'Metadados (título, descrição, tags) completos',
    },
    {
      label: 'YouTube',
      icone: 'youtube',
      done: Boolean(corte.youtube_url_publicado),
      hint: hintDoYoutube(corte),
    },
  ];
}
