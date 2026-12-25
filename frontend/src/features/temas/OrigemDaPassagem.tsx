import { segParaHms } from '@/features/editor/timeUtils';
import { cn, formatarDataLive, formatarDuracao } from '@/lib/utils';
import { duracaoAVista } from './regrasDaPagina';

interface OrigemDaPassagemProps {
  passagem: {
    titulo_da_live?: string | null;
    data_da_live: string;
    inicio_seg: number;
    fim_seg: number;
  };
  className?: string;
}

export const temposDaPassagem = (p: { inicio_seg: number; fim_seg: number }) =>
  `${segParaHms(p.inicio_seg)} → ${segParaHms(p.fim_seg)}`;

/** De que live a passagem veio, em que ponto e quanto dura. */
export function OrigemDaPassagem({ passagem, className }: OrigemDaPassagemProps) {
  const data = formatarDataLive(passagem.data_da_live);
  const semTitulo = data ? `Live de ${data}` : 'Live sem data';
  const origem = passagem.titulo_da_live ? [passagem.titulo_da_live, data].filter(Boolean).join(' · ') : semTitulo;
  return (
    <p className={cn('min-w-0 break-words text-pequeno text-fg-2', className)}>
      {origem} · <span className="font-mono tabular-nums">{temposDaPassagem(passagem)}</span> ·{' '}
      <span className="font-mono tabular-nums">{formatarDuracao(duracaoAVista(passagem))}</span>
    </p>
  );
}
