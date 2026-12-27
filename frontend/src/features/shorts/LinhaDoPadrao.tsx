import type { CSSProperties, ReactNode } from 'react';
import { IconButton } from '@/components/ui/icon-button';
import { Icon, type IconName } from '@/upgrade/Icon';

// Uma decisão que vale para o corte inteiro: o que está escolhido, com o que dá para fazer ali,
// e embaixo o que isso quer dizer e DE ONDE vem. As três linhas (palco, legenda e gancho) usam o
// mesmo desenho para a resposta estar sempre no mesmo lugar.

export const SELECT_DO_PADRAO =
  'h-7 min-w-0 flex-1 rounded-campo border border-campo bg-painel-solido px-2 text-micro outline-none focus-visible:ring-2 focus-visible:ring-foco disabled:opacity-50';

interface Props {
  icone: IconName;
  rotulo: string;
  escolha: ReactNode;
  acoes: ReactNode;
  resumo?: ReactNode;
  /** De onde vem o que vale; sem ela, a linha ainda não sabe. */
  origem?: string;
  /** O que a linha ainda pede: devolver os trechos ao padrão, ou o motivo de não ter salvado. */
  children?: ReactNode;
}

export function LinhaDoPadrao({ icone, rotulo, escolha, acoes, resumo, origem, children }: Props) {
  return (
    <div className="grid grid-cols-[68px_minmax(0,1fr)] items-center gap-x-2 py-1.5">
      <span className="inline-flex items-center gap-1.5 text-pequeno font-semibold text-fg">
        <Icon name={icone} className="text-fg-3" />
        {rotulo}
      </span>
      <span className="flex min-w-0 items-center gap-1">
        {escolha}
        {acoes}
      </span>
      <div className="col-start-2 text-micro leading-snug text-fg-2">
        {resumo}
        <span className="text-fg-3">
          {resumo && origem ? ' — ' : ''}
          {origem}
        </span>
        {children}
      </div>
    </div>
  );
}

/** Um botão da linha: só o ícone, com o nome no leitor de tela e no tooltip. */
export function AcaoDoPadrao({
  icone,
  nome,
  impedimento,
  ...resto
}: {
  icone: ReactNode;
  nome: string;
  /** Por que não dá para usar agora: trava o botão e aparece no lugar do nome. */
  impedimento?: string;
  dica?: string;
  'aria-pressed'?: boolean;
  onClick: () => void;
}) {
  const { dica, ...botao } = resto;
  return (
    <IconButton
      variant="fantasma"
      size="pq"
      aria-label={nome}
      title={impedimento ?? dica ?? nome}
      disabled={Boolean(impedimento)}
      {...botao}
    >
      {icone}
    </IconButton>
  );
}

/** A amostra da cor ao lado do nome dela. */
export function AmostraDaCor({ cor }: { cor: string }) {
  return (
    <span
      aria-hidden
      className="mr-1 inline-block size-2.5 rounded-etiqueta border border-fio-2 bg-[var(--amostra)] align-[-1px]"
      style={{ '--amostra': cor } as CSSProperties}
    />
  );
}

/** Devolve ao padrão os trechos que decidiram por conta própria. Só aparece quando há algum. */
export function FazerTodosSeguirem({ oQue, quantos, gravando, onSeguir }: { oQue: string; quantos: number; gravando: boolean; onSeguir: () => void }) {
  if (quantos === 0) return null;
  return (
    <span className="block">
      {quantos} {quantos === 1 ? 'trecho não segue' : 'trechos não seguem'}.{' '}
      <button
        type="button"
        disabled={gravando}
        aria-label={`fazer todos seguirem ${oQue}`}
        onClick={onSeguir}
        className="text-iris underline decoration-fg-3 underline-offset-2 hover:decoration-current focus-visible:ring-2 focus-visible:ring-foco disabled:opacity-45"
      >
        fazer todos seguirem
      </button>
    </span>
  );
}
