import { Button } from '@/components/ui/button';
import { mensagemErro } from '@/lib/mensagemErro';
import { Icon } from '@/upgrade/Icon';
import type { SuspensaoDaIa } from './api';
import { useRetomarIa, useSuspensoesDaIa } from './useSuspensoesDaIa';

// Issue 578 (RN-52): a IA que falhou várias vezes seguidas para de ser chamada, e só o
// operador sabe se a causa passou. Fica em `App`, no fluxo da coluna como o aviso de
// sincronia: o lote que parou pode ser de outra tela.

interface FaixaProps {
  suspensao: SuspensaoDaIa;
  retomando: boolean;
  erro: string | null;
  aoRetomar: () => void;
}

export function FaixaDaSuspensao({ suspensao, retomando, erro, aoRetomar }: FaixaProps) {
  const { nome, falhas, etapa, mensagem } = suspensao;
  return (
    <div
      role="status"
      className="flex flex-none flex-wrap items-center gap-x-3 gap-y-1 border-b border-aviso bg-aviso/13 px-4 py-1.5 text-pequeno text-aviso shadow-topo"
    >
      <Icon name="triangle-alert" className="flex-none" />
      <span className="font-bold">{nome} suspenso.</span>
      <span className="line-clamp-2 min-w-0 flex-1 [overflow-wrap:anywhere]" title={mensagem}>
        {falhas} chamadas seguidas falharam. A última, em “{etapa}”: {mensagem}
      </span>
      {erro && <span className="text-erro">Não consegui retomar: {erro}</span>}
      <Button
        variant="secundario"
        size="pq"
        onClick={aoRetomar}
        carregando={retomando}
        title="Os lotes de trechos parados continuam. Se a próxima chamada falhar, suspende de novo."
      >
        <Icon name="play" />
        Retomar o {nome}
      </Button>
    </div>
  );
}

function SuspensaoComRetomar({ suspensao }: { suspensao: SuspensaoDaIa }) {
  const retomar = useRetomarIa();
  return (
    <FaixaDaSuspensao
      suspensao={suspensao}
      retomando={retomar.isPending}
      erro={retomar.error ? mensagemErro(retomar.error, 'tente de novo.') : null}
      aoRetomar={() => retomar.mutate(suspensao.provider)}
    />
  );
}

export function AvisoIaSuspensa() {
  return useSuspensoesDaIa().map((suspensao) => (
    <SuspensaoComRetomar key={suspensao.provider} suspensao={suspensao} />
  ));
}
