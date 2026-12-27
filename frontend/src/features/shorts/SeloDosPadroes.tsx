import { useMutationState } from '@tanstack/react-query';
import { mensagemErro } from '@/lib/mensagemErro';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import { padroesDoCorteKey } from './trocarPadrao';

const SITUACOES = {
  gravando: { texto: 'salvando…', icone: 'loader-2', cor: 'text-fg-2' },
  falhou: { texto: 'não salvou', icone: 'triangle-alert', cor: 'text-erro' },
  salvo: { texto: 'salvo', icone: 'check', cor: 'text-ok' },
} as const;

/** Se o que está no bloco está no banco. Vale a última gravação de qualquer uma das linhas. */
export function SeloDosPadroes({ corteId }: { corteId: string }) {
  const gravacoes = useMutationState({
    filters: { mutationKey: padroesDoCorteKey(corteId) },
    select: ({ state }) => ({ status: state.status, erro: state.error, em: state.submittedAt }),
  });
  const ultima = gravacoes.reduce((a, b) => (b.em >= a.em ? b : a), { status: 'idle', erro: null, em: 0 });
  const situacao = gravacoes.some((g) => g.status === 'pending')
    ? 'gravando'
    : ultima.status === 'error' ? 'falhou' : 'salvo';
  const { texto, icone, cor } = SITUACOES[situacao];
  return (
    <span
      role="status"
      title={situacao === 'falhou' ? mensagemErro(ultima.erro, 'erro desconhecido') : undefined}
      className={cn('inline-flex items-center gap-1 text-micro', cor)}
    >
      <Icon name={icone} className={situacao === 'gravando' ? 'animate-spin motion-reduce:animate-none' : undefined} />
      {texto}
    </span>
  );
}
