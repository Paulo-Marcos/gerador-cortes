import { mensagemErro } from '@/lib/mensagemErro';

interface Gravacao {
  error: Error | null;
  submittedAt: number;
}

/**
 * O select volta sozinho ao padrão antigo quando a troca falha: sem isto, voltava calado.
 *
 * Vale a ÚLTIMA gravação: a que deu certo depois apaga o aviso da que tinha falhado.
 */
export function ErroDoPadrao({ gravacoes }: { gravacoes: Gravacao[] }) {
  const ultima = gravacoes.reduce((a, b) => (b.submittedAt > a.submittedAt ? b : a));
  if (!ultima.error) return null;
  return (
    <p role="alert" className="pl-[64px] text-micro leading-relaxed text-erro">
      Não salvou: {mensagemErro(ultima.error, 'erro desconhecido')}
    </p>
  );
}
