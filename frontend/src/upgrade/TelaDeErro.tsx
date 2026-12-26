import { useIsMutating, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useRouteError } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { useToast } from '@/components/ui/toaster';
import { copyTextToClipboard } from '@/lib/clipboard';
import { escritasEmVoo, useEscritasEmVoo } from '@/shared/api';
import {
  detalheDaFalha,
  ehFalhaDeCarga,
  lerFalhaDeCarga,
  recarregarSeResponder,
  type CausaDaFalha,
} from './falhaDaPagina';
import { Icon } from './Icon';

// A tela de erro do app, no lugar da do React Router. `ErroDaPagina` ocupa o miolo e deixa o menu;
// `ErroDoApp` é para quando a própria casca quebra.

type Causa = CausaDaFalha | 'verificando' | 'erro';

const TEXTO: Record<Exclude<Causa, 'verificando'>, { titulo: string; motivo: string }> = {
  atualizado: {
    titulo: 'O app foi atualizado',
    motivo: 'Esta janela ainda está na versão anterior. Recarregue para abrir a página na versão nova.',
  },
  'sem-resposta': {
    titulo: 'O app não está respondendo',
    motivo: 'Ele pode ter sido fechado ou estar reiniciando. Confira se está rodando e recarregue.',
  },
  'nao-carregou': {
    titulo: 'Esta página não carregou',
    motivo: 'O app está no ar, mas não entregou esta página. Recarregue para tentar de novo.',
  },
  erro: {
    titulo: 'Esta página parou por um erro',
    motivo: 'Recarregue para abri-la de novo. Se o erro voltar, o detalhe técnico mostra onde foi.',
  },
};

const EM_ANDAMENTO = 'Há uma gravação ou um envio em andamento: espere terminar, porque recarregar agora pode interromper.';

interface AvisoDaFalhaProps {
  causa: Causa;
  /** Há pedido em voo que a recarga cortaria. */
  emAndamento: boolean;
  detalhe: string;
  aoRecarregar: () => void;
}

export function AvisoDaFalha({ causa, emAndamento, detalhe, aoRecarregar }: AvisoDaFalhaProps) {
  const { notify } = useToast();
  if (causa === 'verificando') {
    return (
      <div role="status" className="grid place-items-center gap-2.5 p-12 text-corpo text-fg-3">
        <Icon name="loader" size={20} />
        Abrindo a página…
      </div>
    );
  }
  const { titulo, motivo } = TEXTO[causa];
  const copiar = async () => {
    if (await copyTextToClipboard(detalhe)) notify('Detalhe técnico copiado.', { tone: 'success' });
    else notify('Não foi possível copiar. Selecione o texto e copie com Ctrl+C.', { tone: 'error' });
  };
  return (
    <div className="mx-auto grid w-full max-w-[640px] gap-3">
      <EstadoDeErro
        titulo={titulo}
        motivo={emAndamento ? `${motivo} ${EM_ANDAMENTO}` : motivo}
        acao="Recarregar"
        aoTentar={aoRecarregar}
      />
      <details className="rounded-cartao border border-fio bg-vidro p-4 text-corpo">
        <summary className="cursor-pointer rounded-etiqueta text-fg-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco">
          Detalhe técnico
        </summary>
        <div className="mt-3 grid justify-items-start gap-3">
          <pre className="m-0 max-h-60 w-full select-text overflow-auto whitespace-pre-wrap break-words font-mono text-pequeno text-fg-2">
            {detalhe}
          </pre>
          <Button variant="secundario" size="pq" onClick={() => void copiar()}>
            <Icon name="copy" />
            Copiar detalhe
          </Button>
        </div>
      </details>
    </div>
  );
}

export function ErroDaPagina() {
  const erro = useRouteError();
  const cliente = useQueryClient();
  // As duas contas: a do cliente da API vê toda gravação; a do TanStack segura o intervalo entre
  // dois passos de uma mesma ação (a IA respondeu, e o navegador ainda vai gravar).
  const emAndamento = useIsMutating() + useEscritasEmVoo() > 0;
  const [causa, setCausa] = useState<Causa>(() => (ehFalhaDeCarga(erro) ? 'verificando' : 'erro'));

  useEffect(() => {
    if (!ehFalhaDeCarga(erro)) return;
    let naTela = true;
    void lerFalhaDeCarga(() => cliente.isMutating() + escritasEmVoo(), () => naTela).then((lida) => {
      if (naTela) setCausa(lida);
    });
    return () => {
      naTela = false;
    };
  }, [erro, cliente]);

  const recarregar = async () => {
    setCausa('verificando');
    if (!(await recarregarSeResponder())) setCausa('sem-resposta');
  };

  return (
    <AvisoDaFalha
      causa={causa}
      emAndamento={emAndamento}
      detalhe={detalheDaFalha(erro)}
      aoRecarregar={() => void recarregar()}
    />
  );
}


export function ErroDoApp() {
  return (
    <div className="ap grid min-h-dvh place-items-center p-6">
      <ErroDaPagina />
    </div>
  );
}
