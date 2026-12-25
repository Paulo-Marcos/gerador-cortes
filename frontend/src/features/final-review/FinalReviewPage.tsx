import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Selo } from '@/components/ui/selo';
import { Etiqueta } from '@/components/ui/etiqueta';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { EstadoVazio } from '@/components/ui/estado-vazio';
import { cn } from '@/lib/utils';
import { Tooltip } from '@/components/ui/tooltip';
import { useToast } from '@/components/ui/toaster';
import { useAbrirPasta, useExportStatus, useProjeto } from '@/features/projeto-detalhe/useProjetoDetalhe';
import { useRenderFinal } from '@/features/editor/useRender';
import { useAtualizarCorte, useToggleFire, useCorte, useCortesProjeto } from '@/features/editor/useCortes';
import { useQuery } from '@tanstack/react-query';
import { finalVideoUrl, resolveThumbUrl } from '@/lib/api';
import { mensagemErro } from '@/lib/mensagemErro';
import { BancadaChrome } from '@/features/editor/BancadaChrome';
import { useShortcuts, type ShortcutBinding } from '@/shared/atalhos/shortcuts';
import { SceneTimeline } from '@/features/editor/fase2/SceneTimeline';
import { calcularDuracaoLiquida } from '@/features/editor/timeUtils';
import { MetadataModal } from '@/features/metadata/MetadataModal';
import { useVelocidadeNoVideo } from '@/hooks/useVelocidadeNoVideo';
import { useVelocidadePlayerPadrao } from '@/features/settings';
import { filtrosApi } from '@/features/post-production/api/filtros';
import {
  finalReviewPath,
  isCorteVideoPronto,
  parseCenasPayload,
} from '@/features/post-production/postProductionNavigation';
import { settingsApi } from '@/features/settings/api';
import { Icon, ICONE_DO_CONCEITO, type IconName } from '@/upgrade/Icon';
import { ApoioDaRevisao } from './ApoioDaRevisao';
import { primarioDaRevisao } from './primarioDaRevisao';
import { PublicarDaRevisao } from './PublicarDaRevisao';
import { TamanhoDoVideo } from './TamanhoDoVideo';

// Atalhos Ctrl+J/K (F-041): mesmos limites usados na tela Bruta.
const SPEED_MIN = 0.25;
const SPEED_MAX = 4;
const SPEED_STEP = 0.25;

// ─────────────────────────────────────────────────────────────
// FinalReviewPage — replica `design_reference/src/v3_final.jsx`.
//
// READ-ONLY: aqui so se editam os Metadados e o veredito. Sem salvar/editar/zoom/+regiao
// nos componentes compartilhados (passa `readOnly={true}`).
//
// Layout: grid 1.5fr 320px / rows 1fr minmax(200px, auto).
//   Player (col 1, row 1) + SceneTimelineReadOnly (col 1, row 2) +
//   ChecklistCard + CapaCard empilhados a direita (col 2, row 1/span 2).
// ─────────────────────────────────────────────────────────────

// D-599: com a casca nova quem desenha a lista de cortes, a trilha e a barra
// de decisao e a CASCA — a tela apenas a alimenta (BancadaChrome).

export function FinalReviewPage() {
  const { id: projetoId = '' } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const corteId = searchParams.get('corte') ?? '';
  const { notify } = useToast();

  const projeto = useProjeto(projetoId);
  const cortesQuery = useCortesProjeto(projetoId);
  const corteQuery = useCorte(corteId);
  const exportStatusQ = useExportStatus(projetoId);
  const abrirPasta = useAbrirPasta();
  // A Revisão não dispara render; acompanha o que a Pós disparou, para reler o
  // status de exportação quando ele terminar (D-727).
  useRenderFinal(corteId, { aoMudarStatus: () => void exportStatusQ.refetch() });
  const atualizarCorte = useAtualizarCorte(corteId, projetoId);
  // D-746: o Fire da Revisão era um botão que não fazia nada.
  const alternarFire = useToggleFire(corteId, projetoId);
  const [metadataOpen, setMetadataOpen] = useState(false);
  const [publicarOpen, setPublicarOpen] = useState(false);
  // D-367: filtro/grade exibido no header do player. No fluxo normal de
  // "Renderizar" o filtro vai `null` e o backend resolve para o global
  // (AppSettings.filtro_global_padrao), entao o global reflete o que foi
  // aplicado. Ressalva: se o global mudar depois do render, mostra o novo.
  const settingsQ = useQuery({ queryKey: ['app-settings'], queryFn: settingsApi.obterSettings });
  const filtrosQ = useQuery({
    queryKey: ['export-filtros'],
    queryFn: () => filtrosApi.listarFiltros(),
  });

  const cortes = useMemo(() => cortesQuery.data ?? [], [cortesQuery.data]);
  const corte = corteQuery.data;
  const exportStatusAtual = exportStatusQ.data?.cortes.find(
    (status) => status.corte_id === corte?.id,
  );
  const videoPronto = corte ? isCorteVideoPronto(corte, exportStatusAtual) : false;
  const cenas = useMemo(
    () => parseCenasPayload(corte?.cenas_remotion).cenas,
    [corte?.cenas_remotion],
  );
  const videoRef = useRef<HTMLVideoElement>(null);
  // D-365: playhead da timeline segue o <video> final (igual ao Pos, que
  // alimenta `currentTime` via onTimeUpdate). Sem isso a timeline ficava
  // congelada em 0 e parecia "nao funcionar".
  const [currentTime, setCurrentTime] = useState(0);

  // Selecao automatica do corte ao entrar em Final sem corteId: prioriza
  // quem ja tem video pronto, mas mantem o usuario em Final (sem cair em
  // Bruto). Navegacao livre entre fases — B-012/I-013.
  useEffect(() => {
    if (corteId || cortes.length === 0) return;
    const escolhido =
      cortes.find((item) =>
        isCorteVideoPronto(
          item,
          exportStatusQ.data?.cortes.find((s) => s.corte_id === item.id),
        ),
      ) ?? cortes[0];
    navigate(`/projetos/${projetoId}/final-review?corte=${escolhido.id}`, { replace: true });
  }, [corteId, cortes, exportStatusQ.data?.cortes, navigate, projetoId]);

  const shortcutBindings = useMemo<ShortcutBinding[]>(
    () => [
      {
        key: ' ',
        group: 'player',
        description: 'Play/pause',
        action: () => {
          const v = videoRef.current;
          if (!v) return;
          if (v.paused) void v.play();
          else v.pause();
        },
      },
      {
        key: 'j',
        mod: 'ctrl',
        group: 'player',
        description: 'Velocidade -0.25',
        action: () => {
          const v = videoRef.current;
          if (!v) return;
          v.playbackRate = Math.max(SPEED_MIN, v.playbackRate - SPEED_STEP);
        },
      },
      {
        key: 'k',
        mod: 'ctrl',
        group: 'player',
        description: 'Velocidade +0.25',
        action: () => {
          const v = videoRef.current;
          if (!v) return;
          v.playbackRate = Math.min(SPEED_MAX, v.playbackRate + SPEED_STEP);
        },
      },
    ],
    [],
  );
  useShortcuts(shortcutBindings, Boolean(corteId));

  if (!projetoId) return <Navigate to="/projetos" replace />;

  if (corteQuery.isError || cortesQuery.isError || exportStatusQ.isError) {
    const failed = corteQuery.error ?? cortesQuery.error ?? exportStatusQ.error;
    return (
      <EstadoDeErro
        className="min-h-screen rounded-none"
        titulo="Erro ao carregar revisão final"
        motivo={mensagemErro(failed, 'O backend não respondeu. Tente de novo.')}
        aoTentar={() => {
          void corteQuery.refetch();
          void cortesQuery.refetch();
          void exportStatusQ.refetch();
        }}
      />
    );
  }

  if (!corteId && !cortesQuery.isLoading && cortes.length === 0) {
    return (
      <EstadoVazio
        className="min-h-screen"
        titulo="Este projeto ainda não tem cortes"
        descricao="Gere ou importe cortes antes de abrir a revisão final."
      />
    );
  }

  if (corteQuery.isLoading || cortesQuery.isLoading || exportStatusQ.isLoading || !corte) {
    return (
      <div role="status" className="flex min-h-screen items-center justify-center text-corpo text-fg-3">
        <Icon name="loader-2" size={20} className="mr-2 animate-spin" />
        Carregando revisão final...
      </div>
    );
  }

  // Navegacao livre entre fases (B-012): permanece em Final mesmo sem
  // video renderizado. Player ganha placeholder mais abaixo.

  const aprovado = ['aprovado', 'processado'].includes(corte.status);

  // Status checklist (conectado aos campos reais do exportStatus + corte).
  const checklistItems: ChecklistItem[] = [
    {
      ok: Boolean(exportStatusAtual?.video_pronto || corte.is_pos_producao === 1),
      label: 'Render final concluído',
      icon: 'check',
    },
    {
      ok: Boolean(exportStatusAtual?.overlays_prontos),
      label: 'Overlays aplicados',
      icon: 'sparkles',
    },
    {
      ok: Boolean(exportStatusAtual?.grade_pronta),
      label: 'Color grade aplicado',
      icon: 'palette',
    },
    {
      ok: Boolean(exportStatusAtual?.metadados_completos),
      label: 'Metadados preenchidos',
      icon: 'file-text',
    },
    {
      ok: Boolean(exportStatusAtual?.thumbnail_pronta),
      label: 'Capa renderizada',
      icon: 'edit-3',
    },
    {
      // D-1044: aqui era "Áudio normalizado", verde fixo ao lado de boletim com aviso
      // de volume. Quem mede o som é o boletim; isto é o que a Pós deixou em aberto.
      ok: Boolean(corte.cenas_validadas),
      label: 'Cenas validadas',
      icon: 'list-checks',
    },
  ];

  // Duracao para timeline: usa duracao real do clip se houver.
  const timelineDuration = Math.max(
    typeof corte.duracao_clip_seg === 'number' && corte.duracao_clip_seg > 0
      ? corte.duracao_clip_seg
      : calcularDuracaoLiquida(corte.inicio_seg, corte.fim_seg, corte.desvios),
    ...cenas.map((c) => c.fim),
    1,
  );

  function aprovarCorte() {
    if (!corte) return;
    if (aprovado) {
      notify('Corte já está aprovado.', { tone: 'info' });
      return;
    }
    // D-1033: aprovar e já dar K desmonta a tela, e o callback do `mutate` não
    // roda depois disso. A promessa roda, e a falha não some em silêncio.
    atualizarCorte.mutateAsync({ status: 'aprovado' }).then(
      () => notify('Corte aprovado.', { tone: 'success' }),
      (e) => notify(mensagemErro(e, 'Erro ao aprovar.'), { tone: 'error' }),
    );
  }


  // D-367: resolve o id do filtro global para o nome amigavel (FiltroExport.nome).
  const filtroGlobalId = settingsQ.data?.filtro_global_padrao;
  const filtroNome =
    filtrosQ.data?.filtros.find((f) => f.id === filtroGlobalId)?.nome ?? filtroGlobalId ?? null;

  // Grid do conteúdo (player + checklist/capa + timeline read-only) —
  // compartilhado entre o shell legado e o Workbench.
  const conteudoFinal = (
    <div className="grid min-h-0 flex-1 grid-cols-[1.5fr_320px] grid-rows-[1fr_minmax(200px,auto)] gap-3 p-3">
      <div className="col-start-1 row-start-1 min-h-0">
        {videoPronto ? (
          <FinalPlayerPanel
            src={finalVideoUrl(projetoId, corte.id)}
            projetoId={projetoId}
            corteId={corte.id}
            onAbrirPasta={() => abrirPasta.mutate(corte.id)}
            abrindoPasta={abrirPasta.isPending}
            videoRef={videoRef}
            onTimeUpdate={setCurrentTime}
            filtroLabel={filtroNome}
          />
        ) : (
          <div className="flex h-full items-center justify-center rounded-cartao border border-dashed border-fio-2 bg-poco p-8 text-center text-fg-3">
            <div className="flex flex-col items-center gap-2">
              <p className="text-secao text-fg">Render final ainda não disponível</p>
              <p className="text-corpo">Gere o vídeo na fase Pós para visualizar aqui.</p>
            </div>
          </div>
        )}
      </div>

      <div className="col-start-2 row-span-2 row-start-1 flex min-h-0 flex-col gap-3 overflow-auto">
        <ChecklistCard items={checklistItems} />
        {/* D-1051: os shorts do corte. D-1015: a saúde técnica do vídeo, que só avisa. */}
        <ApoioDaRevisao corte={corte} videoPronto={videoPronto} player={videoRef} />
        <CapaCard
          titulo={corte.titulo_proposto ?? projeto.data?.titulo_live ?? 'Corte'}
          pronta={Boolean(exportStatusAtual?.thumbnail_pronta)}
          thumbUrl={resolveThumbUrl(projetoId, exportStatusAtual?.thumbnail_path)}
          onEditar={() => setMetadataOpen(true)}
        />
      </div>

      <div className="col-start-1 row-start-2 min-h-0">
        <SceneTimeline
          cenas={cenas}
          currentTime={currentTime}
          duration={timelineDuration}
          layoutYoutube={(corte as unknown as { layout_youtube?: never }).layout_youtube}
          onSeek={(seg) => {
            const v = videoRef.current;
            if (!v) return;
            v.currentTime = Math.max(0, seg);
          }}
          readOnly
          seekable
        />
      </div>
    </div>
  );

  const finalModals = (
    <>
      <MetadataModal
        open={metadataOpen}
        projetoId={projetoId}
        corte={corte}
        onClose={() => setMetadataOpen(false)}
      />
      <PublicarDaRevisao open={publicarOpen} onClose={() => setPublicarOpen(false)} projetoId={projetoId} exportados={exportStatusQ.data?.cortes} />
    </>
  );

  // ── Shell Workbench (Etapa 5 / DE-PARA §5): painel CORTES retrátil +
  // linha de ações no topo do conteúdo da aba; grid final compartilhado.

  return (
    <>
      <BancadaChrome
        projetoId={projetoId}
        tituloLive={projeto.data?.titulo_live ?? 'Live'}
        cortes={cortes}
        corte={corte}
        exportStatus={exportStatusQ.data?.cortes ?? []}
        caminhoDoCorte={(item) => finalReviewPath(projetoId, item.id)}
        sub="confira o render, a capa e o título antes de liberar o lote"
        fire={corte.is_fire}
        sujo={false}
        salvando={atualizarCorte.isPending}
        brutoPronto
        brutoOcupado={false}
        // D-746: um verbo por botão. Salvar, Rejeitar e "Regerar bruto"
        // abriam os metadados; o Fire não fazia nada; o veredito agora é
        // reversível e o primário diz para onde leva.
        onToggleFire={() => alternarFire.mutate()}
        fireOcupado={alternarFire.isPending}
        onAprovar={aprovarCorte}
        barra={{
          veredito: {
            aprovado,
            ocupado: atualizarCorte.isPending,
            onAlternar: () =>
              aprovado ? atualizarCorte.mutate({ status: 'proposto' }) : aprovarCorte(),
          },
          terciario: {
            titulo: 'Metadados do corte — editar aqui',
            icone: 'tags',
            onClick: () => setMetadataOpen(true),
          },
          // Só abre o lote, o mesmo da live e de Metadados: quem publica é o botão de lá.
          primario: primarioDaRevisao(exportStatusQ.data?.cortes ?? [], () => setPublicarOpen(true)),
        }}
      />

      <div className="flex h-full min-h-0 flex-col overflow-hidden">

        {conteudoFinal}
      </div>

      {finalModals}
    </>
  );
}

// ─── FinalPlayerPanel — replica v3_final.jsx:12-39 ──
function FinalPlayerPanel({
  src,
  projetoId,
  corteId,
  onAbrirPasta,
  abrindoPasta,
  videoRef,
  onTimeUpdate,
  filtroLabel,
}: {
  src: string;
  projetoId: string;
  corteId: string;
  onAbrirPasta: () => void;
  abrindoPasta: boolean;
  videoRef: React.RefObject<HTMLVideoElement | null>;
  onTimeUpdate: (segundos: number) => void;
  filtroLabel: string | null;
}) {
  // D-450: abre na velocidade configurada em Ajustes. Aplicado aqui, junto ao
  // <video>, para reagir tambem a troca de `src` (outro corte) — Ctrl+J/K
  // continuam ajustando pontualmente por cima.
  const velocidadePadrao = useVelocidadePlayerPadrao();
  useVelocidadeNoVideo(videoRef, velocidadePadrao, src);
  return (
    <section className="flex h-full flex-col overflow-hidden rounded-cartao border border-fio bg-painel-solido">
      <header className="flex items-center gap-2 border-b border-fio px-3 py-2">
        <span className="text-linha text-fg">Vídeo final</span>
        <TamanhoDoVideo videoRef={videoRef} src={src} />
        {/* D-367 + DE-PARA-v3 §4: o filtro de render é fonte única global
            (I-023 removeu o filtro por projeto/corte, e o render não persiste
            qual usou). O chip portanto identifica o AJUSTE GLOBAL ATUAL — não
            o perfil gravado neste corte, que pode divergir se o ajuste mudou
            depois do render. Rotular assim evita afirmar um dado que o
            back-end não guarda. */}
        {filtroLabel && (
          <Tooltip
            label="Filtro/grade global dos Ajustes — é o perfil usado nos renders enquanto estiver selecionado. O filtro não é gravado por corte."
            side="bottom"
          >
            <Etiqueta className="gap-1">
              <Icon name="palette" />
              Global · {filtroLabel}
            </Etiqueta>
          </Tooltip>
        )}
        <div className="flex-1" />
        <Tooltip label="Baixar MP4" side="bottom">
          <a
            href={src}
            download={`corte-${corteId}.mp4`}
            data-projeto={projetoId}
            className="inline-flex h-botao-pq items-center gap-1 rounded-pilula px-3 text-pequeno text-fg-2 transition-colors hover:bg-vidro-2 hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco motion-reduce:transition-none"
          >
            <Icon name="download" />
            MP4
          </a>
        </Tooltip>
        <Tooltip label="Abrir pasta do render" side="bottom">
          <Button
            type="button"
            variant="secundario"
            size="pq"
            onClick={onAbrirPasta}
            disabled={abrindoPasta}
          >
            {abrindoPasta ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="folder" />}
            Pasta
          </Button>
        </Tooltip>
      </header>
      {/* O vídeo ocupa o que sobra DA SEÇÃO. Qualquer teto de altura tem de
          vir do container externo e nunca envolver esta seção inteira: o
          cabeçalho (specs + filtro + MP4/Pasta) vive aqui dentro e, espremido
          junto, quebra em várias linhas. */}
      <div className="relative min-h-0 flex-1 bg-palco">
        <video
          ref={videoRef}
          src={src}
          controls
          preload="metadata"
          onTimeUpdate={(e) => onTimeUpdate(e.currentTarget.currentTime)}
          className="h-full w-full bg-palco object-contain"
        />
      </div>
    </section>
  );
}

// ─── ChecklistCard — replica v3_final.jsx:176-231 ──
interface ChecklistItem {
  ok: boolean;
  label: string;
  icon: IconName;
}

function ChecklistCard({ items }: { items: ChecklistItem[] }) {
  const okCount = items.filter((i) => i.ok).length;
  const total = items.length;
  const tudoOk = okCount === total;
  return (
    <section className="flex-shrink-0 overflow-hidden rounded-cartao border border-fio bg-vidro">
      <header className="flex items-center gap-2 border-b border-fio px-3 py-2">
        <span className="text-linha text-fg">Checklist</span>
        <Selo tom={tudoOk ? 'ok' : 'convite'} className="num">
          {okCount}/{total}
        </Selo>
      </header>
      <div className="flex flex-col gap-1 p-3">
        {items.map((item, idx) => (
          <ChecklistRow key={idx} item={item} />
        ))}
      </div>
    </section>
  );
}

function ChecklistRow({ item }: { item: ChecklistItem }) {
  return (
    <div
      className={cn(
        'flex items-center gap-2.5 rounded-campo border p-2',
        item.ok
          ? 'border-transparent bg-transparent'
          : 'border-[color-mix(in_srgb,var(--cc-aviso)_22%,transparent)] bg-[color-mix(in_srgb,var(--cc-aviso)_13%,transparent)]',
      )}
    >
      <span
        className={cn(
          'flex size-[22px] flex-shrink-0 items-center justify-center rounded-full border-[1.5px]',
          item.ok ? 'border-ok bg-ok text-sobre-iris' : 'border-aviso text-transparent',
        )}
        aria-hidden
      >
        {item.ok && <Icon name="check" />}
      </span>
      <Icon name={item.icon} className={item.ok ? 'text-fg-3' : 'text-aviso'} />
      <span className={cn('text-corpo', item.ok ? 'font-medium text-fg' : 'font-semibold text-fg')}>
        {item.label}
      </span>
    </div>
  );
}

// ─── CapaCard — replica v3_final.jsx:233-257 ──
function CapaCard({
  titulo,
  pronta,
  thumbUrl,
  onEditar,
}: {
  titulo: string;
  pronta: boolean;
  thumbUrl: string | null;
  onEditar: () => void;
}) {
  return (
    <section className="flex-shrink-0 overflow-hidden rounded-cartao border border-fio bg-vidro">
      <header className="flex items-center gap-2 border-b border-fio px-3 py-2">
        <span className="text-linha text-fg">Capa</span>
        <Selo tom={pronta ? 'ok' : 'convite'}>{pronta ? 'pronta' : 'pendente'}</Selo>
        <div className="flex-1" />
        <Tooltip label="Editar capa (abre Metadados)" side="bottom">
          <Button type="button" variant="fantasma" size="pq" onClick={onEditar}>
            <Icon name={ICONE_DO_CONCEITO.editar} />
            Editar
          </Button>
        </Tooltip>
      </header>
      <div className="p-3">
        <div className="relative aspect-video overflow-hidden rounded-capa bg-poco">
          {/* D-366: mostra a capa renderizada quando existe; senao mantem o
              gradiente + titulo como placeholder. */}
          {thumbUrl ? (
            <img
              src={thumbUrl}
              alt={`Capa de ${titulo}`} width={1280} height={720} loading="lazy"
              className="absolute inset-0 h-full w-full object-cover"
            />
          ) : (
            <div className="absolute bottom-3 left-3 max-w-[80%] text-fg">
              <div className="text-secao">{titulo}</div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
// Type wrapper para evitar warning "ReactNode imported but unused".
export type _FinalChecklistItem = ReactNode;
