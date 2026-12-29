import { mensagemErro } from '@/lib/mensagemErro';
import { useErroDaLinha, type LinhaDeGravacao } from './trocarPadrao';

/** O select volta sozinho ao padrão antigo quando a troca falha: sem isto, voltava calado. */
export function ErroDoPadrao({ corteId, linha }: { corteId: string; linha: LinhaDeGravacao }) {
  const erro = useErroDaLinha(corteId, linha);
  if (!erro) return null;
  return (
    <p role="alert" className="text-micro text-erro">
      Não salvou: {mensagemErro(erro, 'erro desconhecido')}
    </p>
  );
}
