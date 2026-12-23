import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { Selo } from '@/components/ui/selo';
import type { PendenciaDePublicacao } from '@/features/shorts/loteApi';
import { falaDaPendencia, textoDaIdade, vivasForaDoCartao } from '@/features/shorts/pendencias';
import type { LotePublicacao } from '@/features/shorts/shortsApi';
import { useConfirmarPublicacao } from '@/features/shorts/useLotePublicacao';
import { useMudarPendencia, usePendencias } from '@/features/shorts/usePendencias';
import { mensagemErro } from '@/lib/mensagemErro';
import { Icon } from './Icon';

// RN-54 · as publicações que pararam no meio, na gaveta da fila e na tela cheia `/fila`.
//
// O cartão do lote só conhece o lote que está na memória do backend. O que sobrou dos
// anteriores vem do banco e aparece aqui, com a idade. A fila mostra só a pendência viva;
// as vencidas e as dispensadas ficam recolhidas embaixo, contadas, e voltam com "Retomar".

export interface PendenciasNaFilaProps {
  vivas: PendenciaDePublicacao[];
  fora: PendenciaDePublicacao[];
  prazoDias: number;
  falhou: boolean;
  tentarDeNovo: () => void;
  /** Nada a mostrar, nem viva nem fora da fila, e a consulta não falhou. */
  vazia: boolean;
}

/** O que a fila mostra ao lado do cartão deste lote, sem repetir os itens dele. */
export function usePendenciasDaFila(lote: LotePublicacao | null): PendenciasNaFilaProps & { carregando: boolean } {
  const { data, isError, isPending, refetch } = usePendencias();
  const vivas = vivasForaDoCartao(data, lote);
  const fora = data?.fora ?? [];
  return {
    vivas,
    fora,
    prazoDias: data?.prazo_dias ?? 0,
    falhou: isError,
    tentarDeNovo: () => void refetch(),
    vazia: vivas.length === 0 && fora.length === 0 && !isError,
    // Antes da primeira resposta ninguém sabe se há pendência.
    carregando: isPending,
  };
}

const TITULO = 'text-micro text-fg-3';

export function PendenciasNaFila({ vivas, fora, prazoDias, falhou, tentarDeNovo }: PendenciasNaFilaProps) {
  const [aberta, setAberta] = useState(false);
  return (
    <>
      {falhou ? (
        <EstadoDeErro className="p-5" titulo="Não consegui consultar as publicações pendentes" aoTentar={tentarDeNovo} />
      ) : null}
      {vivas.length > 0 ? (
        <section aria-label="Para publicar" className="flex flex-col gap-2">
          <h3 className={`flex items-baseline gap-2 ${TITULO}`}>
            Para publicar
            <span className="font-mono font-medium tabular-nums">{vivas.length}</span>
          </h3>
          <ListaDePendencias pendencias={vivas} />
        </section>
      ) : null}
      {fora.length > 0 ? (
        <section aria-label="Fora da fila" className="flex flex-col gap-2">
          <button
            type="button"
            aria-expanded={aberta}
            onClick={() => setAberta((v) => !v)}
            className={`flex min-h-6 items-center gap-1.5 self-start rounded-ladrilho text-left ${TITULO} hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco`}
          >
            <Icon name={aberta ? 'chevron-down' : 'chevron-right'} className="flex-none" />
            Fora da fila
            <span className="font-mono font-medium tabular-nums">{fora.length}</span>
          </button>
          {aberta ? (
            <>
              <p className="m-0 text-pequeno text-fg-3">
                {`Passaram de ${prazoDias} dias ou foram dispensadas. Nada foi apagado nem cancelado na rede.`}
              </p>
              <ListaDePendencias pendencias={fora} />
            </>
          ) : null}
        </section>
      ) : null}
    </>
  );
}

function ListaDePendencias({ pendencias }: { pendencias: PendenciaDePublicacao[] }) {
  return (
    <ul className="m-0 flex flex-col gap-2 p-0">
      {pendencias.map((p) => (
        <LinhaDaPendencia key={p.id} pendencia={p} />
      ))}
    </ul>
  );
}

function LinhaDaPendencia({ pendencia }: { pendencia: PendenciaDePublicacao }) {
  const mudar = useMudarPendencia();
  const confirmar = useConfirmarPublicacao();
  const fala = falaDaPendencia(pendencia);
  const viva = pendencia.situacao === 'viva';
  const alvo = `${pendencia.rotulo} (${pendencia.plataforma_rotulo})`;
  const ocupada = mudar.isPending || confirmar.isPending;
  const erro = mudar.error ?? confirmar.error;
  const texto = fala.recado || pendencia.detalhe;

  return (
    <li className="flex list-none flex-col gap-2 rounded-cartao border border-fio bg-vidro p-3">
      <div className="flex items-center gap-2">
        <strong className="min-w-0 flex-1 truncate text-corpo" title={pendencia.rotulo}>
          {pendencia.rotulo}
        </strong>
        <Selo tom={viva ? fala.tom : 'inerte'}>{viva ? fala.selo : pendencia.situacao}</Selo>
      </div>
      <span className="font-mono text-micro text-fg-3">
        {[
          pendencia.plataforma_rotulo,
          textoDaIdade(pendencia.idade_dias),
          pendencia.retomada && viva && 'retomada',
          pendencia.agendado_para && `agendado para ${pendencia.agendado_para}`,
        ]
          .filter(Boolean)
          .join(' · ')}
      </span>
      {texto ? <p className="m-0 break-words text-pequeno text-fg-2">{texto}</p> : null}
      <div className="flex flex-wrap justify-end gap-2">
        <Button
          variant="fantasma"
          size="pq"
          disabled={ocupada}
          aria-label={`${fala.publiquei}: ${alvo}`}
          title="Marcar que este vídeo já está no ar"
          onClick={() => confirmar.mutate({ alvoId: pendencia.alvo_id, plataforma: pendencia.plataforma })}
        >
          {fala.publiquei}
        </Button>
        <Button
          variant="secundario"
          size="pq"
          disabled={ocupada}
          carregando={mudar.isPending}
          aria-label={`${viva ? 'Dispensar' : 'Retomar'}: ${alvo}`}
          title={viva ? 'Tirar da fila. Não apaga nem cancela o post; dá para retomar' : 'Devolver à fila, com o prazo recomeçado'}
          onClick={() => mudar.mutate({ id: pendencia.id, gesto: viva ? 'dispensar' : 'retomar' })}
        >
          {viva ? 'Dispensar' : 'Retomar'}
        </Button>
      </div>
      {erro ? (
        <span role="alert" className="text-pequeno text-erro">
          {mensagemErro(erro, 'Não consegui mudar esta publicação. Tente de novo.')}
        </span>
      ) : null}
    </li>
  );
}
