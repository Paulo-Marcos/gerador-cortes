import { useState } from 'react';
import { cn } from '@/lib/utils';
import type { AvaliacaoBruto, VereditoBruto } from '@/features/editor/avaliacao/api/avaliacaoBruto';
import {
  useAvaliacaoBruto,
  useHistoricoAvaliacaoBruto,
  useReavaliarBruto,
} from './useAvaliacaoBruto';
import { AcaoDeIa } from '@/components/ui/acao-de-ia';
import { SeloDeProvider } from '@/components/ui/selo-provider';
import { providerDoModelo, providerEmVoo } from '@/lib/providerIa';
import { mensagemErro } from '@/lib/mensagemErro';
import { ListaDeMotivos, type IdasDoMotivo } from './ListaDeMotivos';
import { NotaEmEstrelas } from './NotaEmEstrelas';
import { useJulgarMotivo, useRegistrarAbertura } from './useAcertoDaNota';

// D-447: o parecer automático sobre a ESTRUTURA do bruto — nota, veredito e os
// pontos que não fecham. Irmão do "o que você mudou" (D-999, o diff sobre a
// PROPOSTA): este lê o resultado, aquele lê a intenção.
//
// O painel não dispara a avaliação no fluxo normal: ela roda sozinha ao fim de
// cada geração de bruto. O botão de reavaliar existe para quando a skill do
// canal muda e o editor quer a nota nova sem regerar o vídeo.

const ROTULO_VEREDITO: Record<VereditoBruto, string> = {
  coesa: 'Estrutura coesa',
  aceitavel: 'Coesa com ressalvas',
  quebrada: 'Estrutura quebrada',
};

const COR_VEREDITO: Record<VereditoBruto, string> = {
  coesa: 'text-ok',
  aceitavel: 'text-aviso',
  quebrada: 'text-erro',
};

// Os dois mapas acima são indexados por valor que veio da REDE. O backend
// normaliza para o vocabulário fechado, mas um `Record` indexado fora da chave
// devolve `undefined` em silêncio — e `undefined` num rótulo vira texto vazio na
// tela, sem erro nenhum para investigar depois. O fallback custa uma linha.
const rotuloDoVeredito = (v: VereditoBruto) => ROTULO_VEREDITO[v] ?? v;
const corDoVeredito = (v: VereditoBruto) => COR_VEREDITO[v] ?? COR_VEREDITO.aceitavel;

function LinhaDeSerie({ avaliacao }: { avaliacao: AvaliacaoBruto }) {
  const quando = avaliacao.criado_em ? new Date(avaliacao.criado_em).toLocaleString() : '—';
  return (
    <li className="flex items-center gap-2 text-micro text-fg-3">
      <span className="font-bold text-fg">{avaliacao.nota}/5</span>
      <span className={corDoVeredito(avaliacao.veredito)}>{avaliacao.veredito}</span>
      <span className="ml-auto font-mono">{quando}</span>
    </li>
  );
}

interface Props extends IdasDoMotivo {
  corteId: string;
}

/** A lista com a marca do operador (RN-92): estar na tela já conta como nota aberta. */
function MotivosDaNota({ corteId, avaliacao, ...idas }: Props & { avaliacao: AvaliacaoBruto }) {
  useRegistrarAbertura(corteId, avaliacao);
  const julgar = useJulgarMotivo(corteId);
  return (
    <>
      <ListaDeMotivos
        avaliacao={avaliacao}
        onJulgar={(indice, julgamento) => julgar.mutate({ avaliacaoId: avaliacao.id, indice, julgamento })}
        salvando={julgar.isPending}
        {...idas}
      />
      {julgar.isError && (
        <p role="alert" className="text-micro text-erro">
          {mensagemErro(julgar.error, 'Não consegui guardar a marca. Tente de novo.')}
        </p>
      )}
    </>
  );
}

export function AvaliacaoBrutoPanel({ corteId, ...idas }: Props) {
  const [historicoAberto, setHistoricoAberto] = useState(false);
  const query = useAvaliacaoBruto(corteId);
  const historico = useHistoricoAvaliacaoBruto(corteId, historicoAberto);
  const reavaliar = useReavaliarBruto(corteId);
  const emVoo = providerEmVoo(reavaliar);

  const avaliacao = query.data ?? null;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-2 py-2">
      <div className="flex items-center gap-2">
        <span className="text-micro font-bold tracking-wide text-fg-3">
          Avaliação do bruto
        </span>
        <SeloDeProvider
          provider={providerDoModelo(avaliacao?.modelo)}
          modelo={avaliacao?.modelo}
        />
        <AcaoDeIa
          rotulo="Reavaliar"
          descricao="Reavaliar o bruto sem regerar o vídeo"
          etapa="avaliacao_do_bruto"
          rotuloEmVoo="avaliando…"
          emVoo={emVoo}
          onGerar={(provider) => reavaliar.mutate(provider)}
          className="ml-auto h-6"
        />
      </div>

      {query.isLoading && (
        <p className="text-micro text-fg-3">Carregando avaliação…</p>
      )}

      {reavaliar.isError && (
        <p className="text-micro text-erro">{mensagemErro(reavaliar.error, 'Não consegui reavaliar.')}</p>
      )}

      {!query.isLoading && !avaliacao && (
        <p className="text-micro leading-snug text-fg-3">
          Ainda sem avaliação. Ela roda sozinha ao final da próxima geração de bruto — ou use
          “reavaliar” para pedir agora.
        </p>
      )}

      {avaliacao && (
        <>
          <div className="flex items-center gap-2">
            <NotaEmEstrelas nota={avaliacao.nota} />
            <span className={cn('text-micro font-semibold', corDoVeredito(avaliacao.veredito))}>
              {rotuloDoVeredito(avaliacao.veredito)}
            </span>
          </div>

          <p className="text-micro text-fg-3">
            {avaliacao.duracao_hms} · {avaliacao.total_emendas} emenda
            {avaliacao.total_emendas === 1 ? '' : 's'} · {Math.round(avaliacao.removido_seg)}s
            removidos
          </p>

          {avaliacao.parecer && (
            <p className="text-micro leading-snug text-fg">{avaliacao.parecer}</p>
          )}

          <MotivosDaNota corteId={corteId} avaliacao={avaliacao} {...idas} />

          <button
            type="button"
            onClick={() => setHistoricoAberto((v) => !v)}
            className="self-start text-micro text-fg-3 underline-offset-2 hover:underline"
          >
            {historicoAberto ? 'ocultar histórico' : 'ver histórico de notas'}
          </button>

          {historicoAberto && (
            <ul className="flex flex-col gap-1">
              {historico.isLoading && (
                <li className="text-micro text-fg-3">carregando…</li>
              )}
              {(historico.data ?? []).map((item) => (
                <LinhaDeSerie key={item.id} avaliacao={item} />
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
