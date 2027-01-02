import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Icon } from '@/components/ui/icon';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { rotaDaMontagem } from '@/features/temas/montagem/MontagensComecadas';
import { mensagemErro } from '@/lib/mensagemErro';
import { MontarResumoDialog } from './MontarResumoDialog';
import { AvisoDaLive } from './PartesDaTela';
import type { ResumoDaLive } from './resumoDaLive';
import { useResumoDaLive } from './useResumoDaLive';

/** RN-93: pedir o resumo da live, ver o andamento e abrir o roteiro que saiu. */
export function FaixaDoResumo({ projetoId }: { projetoId: string }) {
  const [pedindo, setPedindo] = useState(false);
  const { data, error, refetch } = useResumoDaLive(projetoId);
  if (!data) {
    return error ? (
      <Moldura texto={mensagemErro(error, 'Não consegui ler o resumo desta live.')} falhou>
        <Button variant="secundario" size="pq" onClick={() => void refetch()}>
          Tentar de novo
        </Button>
      </Moldura>
    ) : null;
  }
  return (
    <>
      <SituacaoDoResumo resumo={data} aoPedir={() => setPedindo(true)} />
      {pedindo ? <MontarResumoDialog projetoId={projetoId} resumo={data} aoFechar={() => setPedindo(false)} /> : null}
    </>
  );
}

export function SituacaoDoResumo({ resumo, aoPedir }: { resumo: ResumoDaLive; aoPedir: () => void }) {
  const { gerando, falha, impedimento, resumos } = resumo;
  if (gerando) {
    return (
      <AvisoDaLive
        icone="film" titulo="Montando o resumo da live"
        detalhe="a IA está lendo a live inteira; leva alguns minutos, e você pode sair desta tela"
      />
    );
  }
  const convite = 'Um roteiro com os melhores momentos da live, para você revisar antes de gerar o vídeo.';
  const rotulo = falha ? 'Tentar de novo' : resumos.length > 0 ? 'Montar outro' : 'Montar resumo';
  return (
    <Moldura
      texto={impedimento || (falha ? `O resumo não saiu. ${falha}` : resumos.length > 0 ? '' : convite)}
      falhou={Boolean(falha) && !impedimento}
      resumos={resumos}
    >
      <Button variant="secundario" size="pq" disabled={Boolean(impedimento)} onClick={aoPedir}>
        {rotulo}
      </Button>
    </Moldura>
  );
}

interface MolduraProps {
  texto: string;
  falhou?: boolean;
  resumos?: ResumoDaLive['resumos'];
  children: React.ReactNode;
}

function Moldura({ texto, falhou = false, resumos = [], children }: MolduraProps) {
  return (
    <section aria-labelledby="resumo-da-live" className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-cartao border border-fio bg-painel px-4 py-3 shadow-topo">
      <h2 id="resumo-da-live" className="inline-flex items-center gap-2 text-corpo font-semibold text-fg">
        <Icon name="film" size={16} className="text-fg-3" />
        Resumo da live
      </h2>
      <div className="flex min-w-0 flex-1 basis-80 flex-col gap-1">
        {resumos.length > 0 ? (
          <ul className="flex flex-wrap gap-x-5 gap-y-1">
            {resumos.map((r) => (
              <li key={r.tema_id} className="min-w-0">
                <LinkDeAcao asChild className="max-w-full">
                  <Link to={rotaDaMontagem(r.tema_id)}>
                    <span className="truncate">Abrir {r.tema}</span>
                    <span className="flex-none">· {r.passagens === 1 ? '1 passagem' : `${r.passagens} passagens`}</span>
                  </Link>
                </LinkDeAcao>
              </li>
            ))}
          </ul>
        ) : null}
        {texto ? (
          <p role={falhou ? 'alert' : undefined} className={falhou ? 'text-pequeno text-erro' : 'text-pequeno text-fg-2'}>
            {texto}
          </p>
        ) : null}
      </div>
      {children}
    </section>
  );
}
