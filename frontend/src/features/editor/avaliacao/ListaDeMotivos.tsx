import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { ouvirMotivoPath } from '@/features/post-production/postProductionNavigation';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import { AcertoDoMotivo } from './AcertoDoMotivo';
import type { ApontamentoBruto, AvaliacaoBruto, GravidadeApontamento, Julgamento } from './api/avaliacaoBruto';
import { pontoNaTelaDeCorte, porqueSemTempoNaPos, tempoNaPos } from './temposDoMotivo';

// RN-80: cada motivo com os dois tempos dele, e cada tempo é o botão: "Na Pós" toca o vídeo já
// sem os trechos removidos; "No corte" abre a tela de corte, onde se corrige.

const COR_GRAVIDADE: Record<GravidadeApontamento, string> = {
  leve: 'border-fio-2 text-fg-3',
  media: 'border-aviso/50 text-aviso',
  grave: 'border-erro/60 text-erro',
};
const corDaGravidade = (g: GravidadeApontamento) => COR_GRAVIDADE[g] ?? COR_GRAVIDADE.media;

export interface IdasDoMotivo {
  /** Onde o corte começa na live: a origem do relógio "No corte". */
  inicioSeg?: number;
  /** Recebe o instante da live em que o player da tela de corte deve parar. */
  onIrAoPonto?: (seg: number) => void;
  /** A Pós vai tocar um motivo: quem cobre o vídeo sai da frente. */
  onOuvirNaPos?: () => void;
}

interface PropsDoMotivo extends IdasDoMotivo {
  item: ApontamentoBruto;
  caminhoNaPos: string;
  onJulgar?: (julgamento: Julgamento | null) => void;
  salvando?: boolean;
}

interface PropsDaLista extends IdasDoMotivo {
  avaliacao: AvaliacaoBruto;
  /** RN-92: a marca do operador no motivo desta posição. */
  onJulgar?: (indice: number, julgamento: Julgamento | null) => void;
  salvando?: boolean;
}

const TEMPO = 'font-mono tabular-nums';

function Tempos({ item, caminhoNaPos, inicioSeg, onIrAoPonto, onOuvirNaPos }: PropsDoMotivo) {
  const naPos = tempoNaPos(item);
  const noCorte = onIrAoPonto ? pontoNaTelaDeCorte(item, inicioSeg) : null;
  if (!naPos && !noCorte) return null;
  // O nome do motivo vai no botão para quem o lê fora da lista: "Na Pós 09:07" se repete.
  const doMotivo = <span className="sr-only">{item.rotulo}: </span>;
  return (
    <span className="mt-1.5 flex flex-wrap gap-1.5">
      {naPos && (
        <Button asChild variant="secundario" size="pq">
          <Link to={caminhoNaPos} onClick={onOuvirNaPos} title="Tocar na Pós, com os trechos removidos já fora">
            <Icon name="play" />
            {doMotivo}
            Na Pós <span className={TEMPO}>{naPos}</span>
          </Link>
        </Button>
      )}
      {noCorte && (
        <Button
          type="button"
          variant="secundario"
          size="pq"
          title={`Abrir este ponto na tela de corte, em ${noCorte.naLive} da live`}
          onClick={() => onIrAoPonto?.(noCorte.chegaEm)}
        >
          <Icon name="scissors" />
          {doMotivo}
          {noCorte.rotulo} <span className={TEMPO}>{noCorte.tempo}</span>
        </Button>
      )}
    </span>
  );
}

function Motivo(props: PropsDoMotivo) {
  const { item, inicioSeg, onIrAoPonto } = props;
  const porque = porqueSemTempoNaPos(item);
  const temBotao = tempoNaPos(item) || (onIrAoPonto && pontoNaTelaDeCorte(item, inicioSeg));
  return (
    <li className="rounded-md border border-fio-2 bg-poco px-2 py-1.5">
      <span className="flex items-center gap-1.5">
        <span
          className={cn(
            'rounded border px-1 py-px text-micro font-bold tracking-wide',
            corDaGravidade(item.gravidade),
          )}
        >
          {item.gravidade}
        </span>
        <span className="text-micro font-semibold text-fg">{item.rotulo}</span>
        {/* Sem botão, o que a nota escreveu, para não se perder. */}
        {!temBotao && item.momento && (
          <span className="ml-auto font-mono text-micro text-fg-3">{item.momento}</span>
        )}
      </span>
      {item.descricao && (
        <span className="mt-1 block text-micro leading-snug text-fg-3">{item.descricao}</span>
      )}
      <Tempos {...props} />
      {porque && <span className="mt-1 block text-micro leading-snug text-fg-3">{porque}</span>}
      {props.onJulgar && <AcertoDoMotivo motivo={item} onJulgar={props.onJulgar} salvando={props.salvando} />}
    </li>
  );
}

const semOsTrechos = ({ live_seg, sem_momento_no_bruto: porque }: ApontamentoBruto) =>
  live_seg == null && (porque ?? 'nota_antiga') === 'nota_antiga';

export function ListaDeMotivos({ avaliacao, onJulgar, salvando, ...idas }: PropsDaLista) {
  const { apontamentos: itens, id, corte_id, projeto_id } = avaliacao;
  if (itens.length === 0) return <p className="text-micro text-ok">Nenhum ponto de quebra apontado.</p>;
  return (
    <>
      {avaliacao.mesmos_trechos === false && (
        <p className="text-micro leading-snug text-aviso">
          Esta nota avaliou o corte com outros trechos removidos. Os tempos da Pós já são os do
          vídeo de agora, mas a passagem pode ter mudado.
        </p>
      )}
      <ul className="flex flex-col gap-1.5">
        {itens.map((item, idx) => (
          <Motivo
            key={`${item.tipo}-${item.momento}-${idx}`}
            item={item}
            caminhoNaPos={ouvirMotivoPath(projeto_id, corte_id, id, idx)}
            onJulgar={onJulgar && ((julgamento) => onJulgar(idx, julgamento))}
            salvando={salvando}
            {...idas}
          />
        ))}
      </ul>
      {idas.onIrAoPonto !== undefined && itens.every(semOsTrechos) && (
        <p className="text-micro leading-snug text-fg-3">
          Estes motivos não têm um ponto na live para abrir. Se a nota for antiga, reavaliar
          resolve.
        </p>
      )}
    </>
  );
}
