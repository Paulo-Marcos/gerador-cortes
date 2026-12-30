import { memo, useEffect, useMemo, useRef } from 'react';
import { AcaoDeIa } from '@/components/ui/acao-de-ia';
import { Button } from '@/components/ui/button';
import { IconButton } from '@/components/ui/icon-button';
import { Tooltip } from '@/components/ui/tooltip';
import { useIaDaEtapa } from '@/lib/iaPorEtapa';
import type { ProviderIA } from '@/lib/providerIa';
import type { Desvio, TranscricaoLinha } from '@/types/models';
import { Icon } from '@/upgrade/Icon';
import { hmsParaSeg } from '../timeUtils';
import { CabecalhoDoTrecho, FalaQueSai, LinhaDoTrecho, TempoDoTrecho } from './LinhaDoTrecho';
import { AvisoDaRodadaVazia } from './AvisoDaRodadaVazia';
import { naoESilencioDoApp } from './silencioDoCorte';
import { provedorDaUltimaRodada } from './perguntaDosDesvios';

// ───── TrechosList — v2_bruto.jsx:484-548 ─────

// D-422: o badge do trecho mostra o MOTIVO da remoção (repetição, tangente…) em
// vez de um "IA" único para tudo. A resolução vive em `trechoBadge.ts`.
//
// D-1017: cada linha mostra a fala que sai e como a emenda fica, para decidir lendo,
// sem reouvir o corte. A lixeira risca (RN-36): o riscado fica logo abaixo, de onde
// volta. Saiu do RightTabsPanel, que está no teto da catraca de tamanho (D-771).
//
// D-1089 (P10): é a pergunta 2 da aba Decisões. Cada trecho é um bloco que diz de
// quem é a borda — da IA ou sua —, e o que você mexeu pode voltar à borda da IA.

interface RiscadosDoCorteProps {
  riscados: Desvio[];
  linhas: TranscricaoLinha[];
  pendente?: boolean;
  onRestaurar?: (indice: number) => void;
}

function RiscadosDoCorte({ riscados, linhas, pendente, onRestaurar }: RiscadosDoCorteProps) {
  return (
    <details open className="mt-2 border-t border-fio pt-2">
      <summary className="cursor-pointer text-pequeno font-semibold text-fg-2">
        Riscados · {riscados.length}
      </summary>
      <div className="mt-1.5 flex flex-col gap-1.5">
        {riscados.map((desvio, indice) => (
          <div
            key={`${desvio.inicio_hms}-${indice}`}
            className="flex items-start gap-2.5 rounded-campo border border-dashed border-fio px-2.5 py-2"
          >
            <TempoDoTrecho desvio={desvio} />
            <div className="min-w-0 flex-1">
              <CabecalhoDoTrecho desvio={desvio} />
              {desvio.recusa ? (
                <div className="mb-1 text-micro font-semibold leading-[1.4] text-erro">
                  {desvio.recusa}
                </div>
              ) : null}
              <div className="whitespace-pre-wrap break-words text-micro leading-[1.4] text-fg-2">
                {desvio.motivo || '—'}
              </div>
              <FalaQueSai desvio={desvio} linhas={linhas} riscada />
            </div>
            <Tooltip label="Volta para o corte" side="left">
              <IconButton
                type="button"
                variant="fantasma"
                size="pq"
                className="flex-none"
                onClick={() => onRestaurar?.(indice)}
                disabled={pendente}
                aria-label="Restaurar trecho"
              >
                <Icon name="undo-2" />
              </IconButton>
            </Tooltip>
          </div>
        ))}
      </div>
    </details>
  );
}

interface BarraDosTrechosProps {
  emVoo: ProviderIA | null;
  adicionando?: boolean;
  onGerarManual: () => void;
  onGerarTrechosIA: (provider: 'claude' | 'gemini') => void;
  onAdicionarNoCursor?: () => void;
}

/**
 * D-871: "Gerar | Claude | Gemini", e o Manual (raro) como ícone: com o rótulo, não cabia
 * em 344 px. D-1089: no fim da pergunta, depois dos trechos — gerar de novo acrescenta ao
 * que já está, e é o passo seguinte a ler o que a IA propôs, não o primeiro.
 */
function barraDosTrechos({ emVoo, adicionando, onGerarManual, onGerarTrechosIA, onAdicionarNoCursor }: BarraDosTrechosProps) {
  return (
    <div className="flex flex-shrink-0 flex-wrap items-center gap-1.5 px-2.5 pb-2.5 pt-1">
      <AcaoDeIa
        rotulo="Gerar (acrescenta)"
        descricao="Gerar trechos a remover"
        etapa="trechos"
        emVoo={emVoo}
        onGerar={onGerarTrechosIA}
        comNome
        // A linha inteira: dividida com os ícones, "(acrescenta)" virava reticências.
        className="h-[30px] basis-full"
      />
      {onAdicionarNoCursor ? (
        <Tooltip label="Marca 5 s a partir do cursor do player" side="bottom">
          <Button type="button" variant="secundario" size="pq" onClick={onAdicionarNoCursor} disabled={adicionando}>
            <Icon name="plus" size={14} />
            Trecho no cursor
          </Button>
        </Tooltip>
      ) : null}
      <Tooltip label="Importar trechos manualmente (cola JSON da IA)" side="bottom">
        <IconButton
          variant="vidro"
          size="pq"
          className="ml-auto"
          onClick={onGerarManual}
          aria-label="Importar trechos manualmente"
        >
          <Icon name="wand-sparkles" size={16} />
        </IconButton>
      </Tooltip>
    </div>
  );
}

interface CabecalhoDaRodadaProps {
  desvios: Desvio[];
  trechos: number;
  pendente?: boolean;
  onDesfazer?: () => void;
}

/** D-1089: a rodada da IA, com quem a fez e o que desfazê-la tira. Sem rodada, não aparece. */
function cabecalhoDaRodada({ desvios, trechos, pendente, onDesfazer }: CabecalhoDaRodadaProps) {
  if (trechos <= 0) return null;
  const provedor = provedorDaUltimaRodada(desvios);
  return (
    // Quebra em duas linhas na coluna estreita: com reticências, "Claude" era o que sumia.
    <div className="flex flex-shrink-0 flex-wrap items-center justify-between gap-x-2 gap-y-1 px-3 pb-1 pt-1">
      <span className="text-micro font-semibold tracking-[0.04em] text-fg-3">
        rodada da IA{provedor ? ` · ${provedor}` : ''}
      </span>
      <Button type="button" variant="secundario" size="pq" onClick={onDesfazer} disabled={pendente}>
        <Icon name="undo-2" size={14} />
        Desfazer rodada · {trechos} {trechos === 1 ? 'trecho' : 'trechos'}
      </Button>
    </div>
  );
}

function SemTrechos() {
  return (
    <div className="flex flex-col items-center gap-1 py-6 text-center text-pequeno text-fg-3">
      <Icon name="sparkles" size={20} className="opacity-60" />
      Nenhum trecho marcado.
      <span className="text-micro">Use IA / Manual / Silêncios para gerar.</span>
    </div>
  );
}

export interface TrechosListProps {
  desvios: Desvio[];
  selectedDesvioIdx: number | null;
  onSeek: (seg: number) => void;
  /** D-1089: o mesmo "trecho aqui" da timeline e do atalho: 5 s a partir do cursor. */
  onAdicionarTrechoNoCursor?: () => void;
  onRemoverDesvio: (idx: number) => void;
  onGerarManual: () => void;
  onGerarTrechosIA: (provider: 'claude' | 'gemini') => void;
  pending: {
    adicionando?: boolean;
    removendo?: boolean;
    restaurando?: boolean;
    claude?: { isPending: boolean; provider?: string };
  };
  /** A transcrição do corte: é dela que sai a fala de cada trecho. */
  linhas?: TranscricaoLinha[];
  riscados?: Desvio[];
  trechosDaUltimaRodada?: number;
  /** RN-50: quem fez as rodadas vazias seguidas; vazio = nada a avisar. */
  provedoresSemTrechos?: ProviderIA[];
  onRestaurarDesvio?: (indice: number) => void;
  onDesfazerRodada?: () => void;
  /** D-1089 (P10): o trecho ajustado à mão volta à borda da IA, pelo índice gravado. */
  onVoltarABordaDaIa?: (indice: number) => void;
  /** D-1093: na aba Decisões o silêncio do app é da pergunta 1; a lista mostra o resto. */
  semOSilencioDoApp?: boolean;
}

const SEM_LINHAS: TranscricaoLinha[] = [];
const NENHUM_PROVEDOR: ProviderIA[] = [];

/**
 * D-740: o objeto de pendências nasce a cada render do pai; reconstruído a partir dos
 * campos, só muda quando algum deles muda, e o memo da lista segura a redesenhada.
 */
export function usePendenciasDosTrechos(
  pendentes: Omit<TrechosListProps['pending'], 'restaurando'>,
  restaurando?: boolean,
): TrechosListProps['pending'] {
  const { adicionando, removendo } = pendentes;
  const claudePendente = pendentes.claude?.isPending;
  const claudeProvider = pendentes.claude?.provider;
  return useMemo(
    () => ({
      adicionando,
      removendo,
      restaurando,
      claude:
        claudePendente === undefined
          ? undefined
          : { isPending: claudePendente, provider: claudeProvider },
    }),
    [adicionando, removendo, restaurando, claudePendente, claudeProvider],
  );
}

export const TrechosList = memo(function TrechosList({
  desvios,
  selectedDesvioIdx,
  onSeek,
  onAdicionarTrechoNoCursor,
  onRemoverDesvio,
  onGerarManual,
  onGerarTrechosIA,
  pending,
  linhas = SEM_LINHAS,
  riscados = [],
  trechosDaUltimaRodada = 0,
  provedoresSemTrechos = NENHUM_PROVEDOR,
  onRestaurarDesvio,
  onDesfazerRodada,
  onVoltarABordaDaIa,
  semOSilencioDoApp,
}: TrechosListProps) {
  const iaDaEtapa = useIaDaEtapa('trechos');
  // O índice `i` é o da lista inteira do corte: é por ele que se risca, mesmo filtrada.
  const sortedWithOriginalIdx = useMemo(
    () =>
      desvios
        .map((d, i) => ({ d, i }))
        .filter(({ d }) => !semOSilencioDoApp || naoESilencioDoApp(d))
        .sort((a, b) => hmsParaSeg(a.d.inicio_hms) - hmsParaSeg(b.d.inicio_hms)),
    [desvios, semOSilencioDoApp],
  );
  const origIdxToSortedPos = useMemo(() => {
    const map = new Map<number, number>();
    sortedWithOriginalIdx.forEach(({ i }, sortPos) => map.set(i, sortPos));
    return map;
  }, [sortedWithOriginalIdx]);
  const itemRefs = useRef<(HTMLDivElement | null)[]>([]);

  useEffect(() => {
    if (selectedDesvioIdx == null || selectedDesvioIdx < 0) return;
    const sortedPos = origIdxToSortedPos.get(selectedDesvioIdx);
    if (sortedPos == null) return;
    itemRefs.current[sortedPos]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [selectedDesvioIdx, origIdxToSortedPos]);

  const ocupado = pending.removendo || pending.restaurando;

  return (
    // Sem rolagem própria: quem rola é a coluna das Decisões, com as três perguntas.
    <div className="flex flex-col">
      {cabecalhoDaRodada({
        desvios,
        trechos: trechosDaUltimaRodada,
        pendente: pending.restaurando,
        onDesfazer: onDesfazerRodada,
      })}
      <AvisoDaRodadaVazia
        semTrechos={provedoresSemTrechos}
        gerando={Boolean(pending.claude?.isPending)}
        onGerar={onGerarTrechosIA}
      />
      <div className="flex flex-col gap-1.5 px-2.5 py-1.5">
        {/* Com o aviso, "use IA para gerar" contradiria a rodada que acabou de voltar vazia. */}
        {sortedWithOriginalIdx.length === 0 && provedoresSemTrechos.length === 0 && <SemTrechos />}
        {sortedWithOriginalIdx.map(({ d, i }, sortPos) => (
          <div
            key={`${d.inicio_hms}-${i}`}
            ref={(el) => {
              itemRefs.current[sortPos] = el;
            }}
          >
            <LinhaDoTrecho
              desvio={d}
              ativo={selectedDesvioIdx === i}
              linhas={linhas}
              pendente={ocupado}
              onSeek={onSeek}
              onRiscar={() => onRemoverDesvio(i)}
              onVoltarABordaDaIa={onVoltarABordaDaIa ? () => onVoltarABordaDaIa(i) : undefined}
            />
          </div>
        ))}
      </div>
      {barraDosTrechos({
        emVoo: pending.claude?.isPending ? ((pending.claude.provider as ProviderIA | undefined) ?? iaDaEtapa) : null,
        adicionando: pending.adicionando,
        onGerarManual,
        onGerarTrechosIA,
        onAdicionarNoCursor: onAdicionarTrechoNoCursor,
      })}
      {riscados.length > 0 ? (
        <div className="px-2.5 pb-2">
          <RiscadosDoCorte
            riscados={riscados}
            linhas={linhas}
            pendente={pending.restaurando}
            onRestaurar={onRestaurarDesvio}
          />
        </div>
      ) : null}
    </div>
  );
});
