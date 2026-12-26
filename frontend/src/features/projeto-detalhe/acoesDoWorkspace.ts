import { ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import type { ScreenAction } from '@/upgrade/ScreenHeader';

// ─────────────────────────────────────────────────────────────────
// D-867 · As ações do cabeçalho do Workspace.
//
// Onda 3, nota 2: Reanalisar, refazer a transcrição, auditar a análise e
// abrir a pasta eram uma fileira de ícones soltos no meio da tela — quatro
// desenhos sem nome, cada um com uma cor, disputando peso com as decisões
// da live. São ações raras: vão para um "Mais" (⋯) no cabeçalho, com
// rótulo. No cabeçalho ficam só o que se faz com a live inteira e com
// frequência: ver no YouTube e criar um corte.
// ─────────────────────────────────────────────────────────────────

type Parametros = {
  youtubeUrl?: string | null;
  temCortes: boolean;
  /** RN-69: o vídeo montado não tem live para analisar nem legenda para baixar. */
  montado?: boolean;
  /** D-1032: a lista de cortes não carregou; "0 cortes" seria mentira. */
  listaIndisponivel?: boolean;
  abrindoPasta: boolean;
  refazendoTranscricao: boolean;
  novoCorte: () => void;
  reanalisar: () => void;
  refazerTranscricao: () => void;
  auditar: () => void;
  abrirPasta: () => void;
};

export function acoesDoWorkspace(p: Parametros): ScreenAction[] {
  return [
    ...(p.youtubeUrl
      ? [
          {
            icone: 'external-link' as const,
            texto: 'Ver no YouTube',
            onClick: () => window.open(p.youtubeUrl!, '_blank', 'noopener,noreferrer'),
          },
        ]
      : []),
    { icone: 'plus', texto: 'Novo corte', onClick: p.novoCorte },
    {
      icone: 'more-horizontal',
      texto: 'Mais',
      menu: [
        ...(p.montado ? [] : daLive(p)),
        {
          icon: 'hard-drive',
          label: 'Abrir a pasta do projeto',
          disabled: p.abrindoPasta,
          onClick: p.abrirPasta,
        },
      ],
    },
  ];
}

/** O que só faz sentido numa live do YouTube. */
function daLive(p: Parametros): OverflowMenuItem[] {
  return [
    {
      icon: 'brain',
      label: 'Reanalisar',
      title: p.listaIndisponivel ? 'A lista de cortes ainda não carregou: espere ou tente de novo antes de analisar.' : undefined,
      disabled: p.listaIndisponivel,
      onClick: p.reanalisar,
    },
    {
      icon: 'rotate-ccw',
      label: 'Refazer transcrição',
      title: 'Re-baixa as legendas em json3 e re-sincroniza todos os cortes.',
      disabled: p.refazendoTranscricao,
      onClick: p.refazerTranscricao,
    },
    {
      icon: ICONE_DO_CONCEITO.auditar,
      label: 'Auditar análise',
      title: p.temCortes
        ? 'Ver por que a IA escolheu cada corte e o que foi descartado.'
        : 'A live está sem cortes: não há análise para auditar.',
      disabled: !p.temCortes,
      onClick: p.auditar,
    },
  ];
}
