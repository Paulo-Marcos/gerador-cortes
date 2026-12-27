import { mensagemErro } from '@/lib/mensagemErro';

/** O select volta sozinho ao padrão antigo quando a troca falha: sem isto, voltava calado. */
export function ErroDoPadrao({ erro }: { erro: Error | null }) {
  if (!erro) return null;
  return (
    <p role="alert" className="pl-[64px] text-micro leading-relaxed text-erro">
      O padrão não mudou: {mensagemErro(erro, 'não consegui salvar')}
    </p>
  );
}
