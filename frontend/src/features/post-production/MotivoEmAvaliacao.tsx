import { useEffect, useEffectEvent } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { IconButton } from '@/components/ui/icon-button';
import { pontoNaTelaDeCorte, porqueSemTempoNaPos, tempoNaPos } from '@/features/editor/avaliacao/temposDoMotivo';
import type { AvaliacaoBruto } from '@/features/editor/avaliacao/api/avaliacaoBruto';
import { AcertoDeduzido, BotoesDoAcerto } from '@/features/editor/avaliacao/AcertoDoMotivo';
import { useJulgarMotivo, useRegistrarAbertura } from '@/features/editor/avaliacao/useAcertoDaNota';
import { useAvaliacaoBruto } from '@/features/editor/avaliacao/useAvaliacaoBruto';
import { mensagemErro } from '@/lib/mensagemErro';
import { Icon } from '@/upgrade/Icon';
import { motivoPedido, ouvirMotivoPath, postProductionPath, rawEditorPath } from './postProductionNavigation';
import type { TrechoNaPos } from './useTocarNaPos';

interface Props {
  projetoId: string;
  corteId: string;
  /** A Pós já sabe que vídeos o corte tem: antes disso, tocar poderia ser no vídeo errado. */
  pronto: boolean;
  onTocar: (trecho: TrechoNaPos) => void;
  onPausar: () => void;
  onFechar: () => void;
}

/** RN-92: a IA acertou neste motivo? */
function MarcaDoMotivo({ corteId, nota, indice }: { corteId: string; nota: AvaliacaoBruto; indice: number }) {
  const julgar = useJulgarMotivo(corteId);
  return (
    <>
      <BotoesDoAcerto
        motivo={nota.apontamentos[indice]}
        onJulgar={(julgamento) => julgar.mutate({ avaliacaoId: nota.id, indice, julgamento })}
        salvando={julgar.isPending}
      />
      {julgar.isError && (
        <p role="alert" className="m-0 text-micro text-erro">
          {mensagemErro(julgar.error, 'Não consegui guardar a marca. Tente de novo.')}
        </p>
      )}
    </>
  );
}

/**
 * RN-80: ouvir, julgar, corrigir. O motivo que se está ouvindo fica numa faixa acima do player,
 * sem cobrir o vídeo, com a ida à tela de corte e ao próximo. Mora no endereço (`nota` e
 * `motivo`): a tela de corte abre a Pós nele, e o "voltar" do navegador o traz de volta.
 */
export function MotivoEmAvaliacao({ projetoId, corteId, pronto, onTocar, onPausar, onFechar }: Props) {
  const [busca] = useSearchParams();
  const navigate = useNavigate();
  // Cada clique é uma navegação, mesmo para o motivo que já está aberto: ele toca de novo.
  const { key: visita } = useLocation();
  const nota = useAvaliacaoBruto(corteId).data;
  const pedido = motivoPedido(busca);
  // A nota nova tem outros motivos: o número do endereço não vale para ela.
  const motivos = nota && pedido?.notaId === nota.id ? nota.apontamentos : [];
  const indice = pedido?.indice ?? 0;
  const motivo = motivos[indice];
  const seg = motivo?.momento_no_bruto_seg;
  const fonte = nota?.video_na_pos;

  useRegistrarAbertura(corteId, motivo && nota);

  function ouvir() {
    if (seg != null && fonte) onTocar({ seg, fonte });
    else onPausar();
  }
  const aoAbrir = useEffectEvent(ouvir);
  const aberto = pronto && motivo !== undefined;
  useEffect(() => {
    if (aberto) aoAbrir();
    // A nota relida pode trazer outro tempo: o bruto foi gerado de novo.
  }, [aberto, visita, seg, fonte]);
  const aoFechar = useEffectEvent(onFechar);
  useEffect(() => {
    if (!aberto) return;
    return () => aoFechar();
  }, [aberto]);

  if (!nota || !motivo) return null;
  const tempo = tempoNaPos(motivo);
  const irPara = (caminho: string) => navigate(caminho, { replace: true });
  return (
    <section
      aria-label="Motivo em avaliação"
      data-parte="motivo-em-avaliacao"
      className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1.5 rounded-campo border border-fio bg-vidro px-3 py-1 text-pequeno text-fg-2"
    >
      <p role="status" className="m-0 min-w-0 flex-1 basis-80">
        <span className="font-semibold text-fg">
          Motivo {indice + 1} de {motivos.length} · {motivo.rotulo}
        </span>
        {tempo && <span className="font-mono tabular-nums"> {tempo}</span>}
        <span className="line-clamp-2" title={motivo.descricao}>
          {porqueSemTempoNaPos(motivo) ?? motivo.descricao}
        </span>
        {tempo && nota.mesmos_trechos === false && (
          <span className="block text-micro text-aviso">
            A nota avaliou o corte com outros trechos removidos: a passagem pode ter mudado.
          </span>
        )}
        <AcertoDeduzido motivo={motivo} />
      </p>
      {/* A marca fica sob os botões, ao lado do texto: uma linha a mais tiraria altura do vídeo. */}
      <div className="flex flex-col items-end gap-0.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
          {tempo && (
            <Button type="button" variant="fantasma" size="pq" onClick={ouvir}>
              <Icon name="play" />
              Tocar de novo
            </Button>
          )}
          <Button asChild variant="secundario" size="pq">
            <Link to={rawEditorPath(projetoId, corteId, pontoNaTelaDeCorte(motivo, undefined)?.chegaEm)}>
              <Icon name="scissors" />
              Corrigir na tela de corte
            </Link>
          </Button>
          <Button
            type="button"
            variant="secundario"
            size="pq"
            disabled={indice + 1 >= motivos.length}
            title={indice + 1 >= motivos.length ? 'Este é o último motivo da nota' : undefined}
            onClick={() => irPara(ouvirMotivoPath(projetoId, corteId, nota.id, indice + 1))}
          >
            Próximo motivo
            <Icon name="arrow-right" />
          </Button>
          <IconButton
            variant="fantasma"
            aria-label="Fechar o motivo"
            title="Fechar o motivo"
            onClick={() => irPara(postProductionPath(projetoId, corteId))}
          >
            <Icon name="x" />
          </IconButton>
        </div>
        <MarcaDoMotivo corteId={corteId} nota={nota} indice={indice} />
      </div>
    </section>
  );
}
