import { useMutationState } from '@tanstack/react-query';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import { useLeiturasDosPadroes, usePalcoNaoLevado } from './leiturasDosPadroes';
import { padroesDoCorteKey } from './trocarPadrao';

const SITUACOES = {
  gravando: { texto: 'salvando…', icone: 'loader-2', cor: 'text-fg-2' },
  falhou: { texto: 'não salvou', icone: 'triangle-alert', cor: 'text-erro' },
  semLer: { texto: 'não conferido', icone: 'triangle-alert', cor: 'text-aviso' },
  lendo: { texto: 'carregando…', icone: 'loader-2', cor: 'text-fg-2' },
  salvo: { texto: 'salvo', icone: 'check', cor: 'text-ok' },
} as const;

/** Se o que está no bloco está no banco. O motivo de cada falha aparece escrito na linha dela. */
export function SeloDosPadroes({ corteId }: { corteId: string }) {
  const gravacoes = useMutationState({
    filters: { mutationKey: padroesDoCorteKey(corteId) },
    select: ({ state }) => ({ status: state.status, em: state.submittedAt }),
  });
  const { falharam, carregando } = useLeiturasDosPadroes(corteId);
  const naoLevado = usePalcoNaoLevado(corteId);
  const situacao = () => {
    if (gravacoes.some((g) => g.status === 'pending')) return 'gravando';
    const ultima = gravacoes.reduce((a, b) => (b.em >= a.em ? b : a), { status: 'idle', em: 0 });
    if (ultima.status === 'error' || naoLevado) return 'falhou';
    if (falharam.length > 0) return 'semLer';
    return carregando ? 'lendo' : 'salvo';
  };
  const { texto, icone, cor } = SITUACOES[situacao()];
  return (
    <span role="status" className={cn('inline-flex items-center gap-1 text-micro', cor)}>
      <Icon name={icone} className={icone === 'loader-2' ? 'animate-spin motion-reduce:animate-none' : undefined} />
      {texto}
    </span>
  );
}
