import { useEffect, useMemo, useRef, useState } from 'react';
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useExportStatus, useProjeto } from '@/features/projeto-detalhe/useProjetoDetalhe';
import { useVelocidadePlayerPadrao } from '@/features/settings';
import { useRenderFinal, useStudioUrl } from '@/features/editor/useRender';
import { avisoDoFimDoRender } from './renderEtapas';
import { useAtualizarCorte, useCorte, useCortesProjeto, useToggleFire } from '@/features/editor/useCortes';
import { useValidarPlanoDaPos } from './useValidarPlanoDaPos';
import { useVelocidadeDaPos } from './useVelocidadeDaPos';
import { alternarModoFoco } from '@/upgrade/modoFoco';
import { useModoFocoAtivo } from '@/upgrade/useModoFoco';
import { useGerarBruto, useStatusBruto } from '@/features/editor/useBruto';
import { mensagemDaFalhaDoBruto } from '@/features/editor/editorEditState';
import { finalVideoUrl, gradedVideoUrl, rawVideoBustedUrl } from '@/lib/api';
import { mensagemErro } from '@/lib/mensagemErro';
import { useToast } from '@/components/ui/toaster';
import { Button } from '@/components/ui/button';
import { ConfirmDialog, useConfirmacao } from '@/components/ui/confirm-dialog';
import type { CenaRemotion } from '@/types/models';
import type { PlayerHandle } from '@/features/editor/fase1/PlayerPanel';
import { EditorFase2 } from '@/features/editor/fase2/EditorFase2';
import { criarRelogioDoPlayer } from '@/features/editor/fase2/relogioDoPlayer';
import { useShortcuts, type ShortcutBinding } from '@/shared/atalhos/shortcuts';
import { shortcutFromRegistry } from '@/shared/atalhos/shortcutsRegistry';
import { Icon } from '@/upgrade/Icon';
import { montarTira } from '@/upgrade/tiraDoCorte';
import { BancadaChrome } from '@/features/editor/BancadaChrome';
import { NotaDoBruto } from '@/features/editor/avaliacao/NotaDoBruto';
import { brutoEmAndamento } from '@/features/editor/statusDoBruto';
import { MetadadosDoCorteModal, statusMinimo } from '@/features/metadata/MetadadosDoCorteModal';
import { TiraDoCorteAp } from '@/upgrade/TiraDoCorteAp';
import { useWorkbenchQueueOptional } from '@/shared/filaGlobal/useWorkbenchQueue';
import { rotuloCurtoProjeto } from '@/shared/filaGlobal/rotulo';
import { RenderStepsModal } from './RenderStepsModal';
import { CarregandoCenas, FalhaDaPos } from './esperaDaPos';

// D-599: com a casca nova quem desenha a lista de cortes, a trilha e a barra
// de decisao e a CASCA — a tela apenas a alimenta (BancadaChrome).

// I-029 v2: setas movem 3s; mesmo step usado na tela Bruta para a UX nao mudar.
const SEEK_STEP_SEG = 3;
import {
  pickPostProductionEntryCut,
  postProductionPath,
  montarPrimarioDaPos,
  nuncaGerouBruto,
  rawEditorPath,
  resolveRenderCompletionPath,
  parseCenasPayload,
  resolverVideoFonte,
  fontesDisponiveis,
  resolverVideoFonteEfetiva,
  type VideoFontePos,
} from './postProductionNavigation';

export function ScenesPostProductionPage() {
  const { id: projetoId = '' } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const corteId = searchParams.get('corte') ?? '';
  const forcePhase2 = searchParams.get('fase') === '2';

  const projeto = useProjeto(projetoId);
  const cortesQuery = useCortesProjeto(projetoId);
  const corteQuery = useCorte(corteId);
  const exportStatusQ = useExportStatus(projetoId);
  const statusBruto = useStatusBruto(corteId);

  const [cenas, setCenas] = useState<CenaRemotion[]>([]);
  // D-657: o tempo do player mora num relógio, não no estado da página. Aqui
  // ele só era repassado — e cada um dos 30 frames/s re-renderizava a tela toda.
  const [relogio] = useState(() => criarRelogioDoPlayer());
  // D-450: velocidade padrao vinda de Ajustes (app_settings), reaplicada quando
  // a preferencia chega da API ou muda la. As acoes sao estaveis (dispatch), entao
  // os atalhos abaixo nao se religam a cada troca de velocidade.
  const velocidade = useVelocidadeDaPos(useVelocidadePlayerPadrao());
  const { diminuir, aumentar, alternar } = velocidade;
  // Issue 563: o modo foco e da casca (D-1085); aqui a tela so deixa de desenhar
  // o que nao e player nem linha do tempo. O painel lateral se esconde sozinho
  // (`PainelLateralComPiso`).
  const foco = useModoFocoAtivo();
  // Cache-buster do <video>: bumpado automaticamente quando a geração do
  // bruto termina (status -> 'pronto') para o Remotion Player remontar com a
  // URL nova (via `key={src}` no Player) e re-fetchar o arquivo do disco.
  const [videoBust, setVideoBust] = useState<number>(() => Date.now());
  const [metadataOpen, setMetadataOpen] = useState(false);
  // D-430: fonte do player escolhida a mao. `null` = segue o padrao
  // bruto-first do D-368. Zerada ao trocar de corte (effect abaixo).
  const [fonteEscolhida, setFonteEscolhida] = useState<VideoFontePos | null>(null);
  const ultimoStatusBrutoRef = useRef<string | undefined>(undefined);
  const gradeFaseRef = useRef(false);
  const brutoEmGeracaoRef = useRef(false);
  const playerRef = useRef<PlayerHandle>(null);
  const { notify: notifyToast } = useToast();

  const brutoEmGeracao = brutoEmAndamento(statusBruto.data?.status);

  useEffect(() => {
    const anterior = ultimoStatusBrutoRef.current;
    const atual = corteQuery.data && statusBruto.data?.status;
    ultimoStatusBrutoRef.current = atual;
    const eraProcessando = brutoEmAndamento(anterior);
    if (eraProcessando && atual === 'pronto') {
      setVideoBust(Date.now());
    }
    // Transitou para erro: avisa com o número do corte (por isso espera ele chegar), que o aviso segue o operador.
    if (atual && atual.startsWith('erro:') && anterior !== atual) {
      const msg = atual.replace(/^erro:\s*/, '');
      notifyToast(mensagemDaFalhaDoBruto(msg), { title: `Corte #${corteQuery.data?.numero}.`, tone: 'error' });
    }
  }, [statusBruto.data?.status, notifyToast, corteQuery.data]);

  const cortes = useMemo(() => cortesQuery.data ?? [], [cortesQuery.data]);
  const corte = corteQuery.data;
  // Fila global do Workbench: registrar o job deixa o render visível em
  // qualquer tela (a aba não bloqueia). Null no shell legado.
  const workbenchQueue = useWorkbenchQueueOptional();
  const {
    renderFinal,
    pipelineStatus,
    marcado: renderFinalLocal,
    rodando: renderFinalRunning,
    progresso: renderFinalProgress,
    modalDeInicioAberto: renderStartModalOpen,
    setModalDeInicioAberto: setRenderStartModalOpen,
    pedir: renderizarFinal,
    iniciar: startRenderFinal,
  } = useRenderFinal(corteId, {
    aoMudarStatus: () => void exportStatusQ.refetch(),
    aoAcabar: ({ concluiu, status, assistiu }) => {
      // D-746: a falha só limpava o estado — o operador ficava esperando um
      // render que já tinha morrido. D-1057: render parcial e backend reiniciado
      // também avisam, porque a tela fica aqui com o vídeo que já tinha, e esse
      // vídeo não é o resultado do pedido.
      const aviso = avisoDoFimDoRender(status);
      if (aviso) {
        notifyToast(aviso.texto, { tone: aviso.tom });
      }
      // Render concluído: jogar o usuário direto na tela final, mesmo com
      // ?fase=2 preservado, porque aqui o vídeo passou a estar pronto.
      const renderTarget = resolveRenderCompletionPath({ projetoId, corteId, finished: concluiu && assistiu });
      if (renderTarget) navigate(renderTarget, { replace: true });
    },
    // A fila global acompanha o render: "renderizar em 2º plano" não bloqueia a aba.
    aoIniciar: () =>
      workbenchQueue?.registerJob({
        corteId,
        projetoId,
        rotulo: `${rotuloCurtoProjeto(projeto.data?.titulo_live)} · corte ${corte?.numero ?? '?'} → render`,
      }),
    aoFalharAoIniciar: (erro) =>
      notifyToast(
        `Não consegui iniciar o render: ${mensagemErro(erro, 'erro desconhecido.')}`,
        { tone: 'error' },
      ),
  });
  const gerarBruto = useGerarBruto(corteId, projetoId);
  // D-746: veredito e Fire de verdade na Pós. Antes "Aprovar corte" disparava
  // o render final e o Fire era um botão que não fazia nada.
  const atualizarCorte = useAtualizarCorte(corteId, projetoId);
  const alternarFire = useToggleFire(corteId, projetoId);
  const confirmacao = useConfirmacao();
  const studioUrl = useStudioUrl(corteId);

  const payload = useMemo(() => parseCenasPayload(corte?.cenas_remotion), [corte?.cenas_remotion]);
  // D-1164: "Validar plano" é o primário da barra enquanto o plano não foi validado.
  // As cenas editadas e ainda não salvas não entram na validação.
  const { validarOPlano, validando } = useValidarPlanoDaPos(corteId, projetoId, cenas !== payload.cenas);

  useEffect(() => {
    setCenas(payload.cenas);
    relogio.marcar(0);
  }, [payload.cenas, corteId, relogio]);

  useEffect(() => {
    setFonteEscolhida(null);
  }, [corteId]);

  // D-430: `usePipelineStatus` so faz polling durante o render, entao quando a
  // regeracao do bruto termina o `fases.raw` continua `false` em cache — o
  // botao "Regerar bruto" ficava na tela e o player seguia na fonte antiga ate
  // um reload. Refetcha na borda de descida de `brutoEmGeracao`.
  useEffect(() => {
    if (brutoEmGeracaoRef.current && !brutoEmGeracao) {
      void pipelineStatus.refetch();
    }
    brutoEmGeracaoRef.current = brutoEmGeracao;
  }, [brutoEmGeracao, pipelineStatus]);

  // I-030: assim que pipelineStatus reporta fases.grade=true, forca o refetch
  // do exportStatus para o checklist/sidebar refletirem grade_pronta sem
  // esperar o poll de 8s. (Ate D-430 o backend tambem apagava o raw nesse
  // ponto; hoje o bruto sobrevive, mas o refetch segue valendo pela grade.)
  useEffect(() => {
    const gradeAtual = Boolean(pipelineStatus.data?.fases?.grade);
    if (gradeAtual && !gradeFaseRef.current) {
      void exportStatusQ.refetch();
    }
    gradeFaseRef.current = gradeAtual;
  }, [exportStatusQ, pipelineStatus.data?.fases?.grade]);

  useEffect(() => {
    if (corteId || cortes.length === 0) return;
    const escolhido = pickPostProductionEntryCut(cortes, exportStatusQ.data?.cortes) ?? cortes[0];
    if (!escolhido) return;
    navigate(
      `/projetos/${projetoId}/post-production?corte=${escolhido.id}${forcePhase2 ? '&fase=2' : ''}`,
      {
        replace: true,
      },
    );
  }, [corteId, cortes, exportStatusQ.data?.cortes, forcePhase2, navigate, projetoId]);

  // I-025 (freeze player na render): congela a URL do player enquanto a
  // render esta rodando. Sem isso, o swap raw→graded mid-render faz o
  // playerKey do CenaPlayerPanel mudar e o Remotion Player remonta no meio
  // da escrita do graded.mp4 → tela preta ate a render terminar. Hooks
  // declarados aqui (antes dos early returns) para nao violar Rules of
  // Hooks; o snapshot real do src acontece via `liveSrcRef.current = videoSrc`
  // mais abaixo, e o effect le esse ref no momento do flip de runtime.
  const liveSrcRef = useRef<string>('');
  const [pinnedSrc, setPinnedSrc] = useState<string | null>(null);
  useEffect(() => {
    const running = Boolean(
      renderFinalLocal || pipelineStatus.data?.running || renderFinal.isPending,
    );
    if (running) {
      setPinnedSrc((current) => current ?? (liveSrcRef.current || null));
    } else {
      setPinnedSrc(null);
    }
  }, [renderFinalLocal, pipelineStatus.data?.running, renderFinal.isPending]);

  const seekRelativo = (delta: number) => {
    const player = playerRef.current;
    if (!player) return;
    const t = player.getCurrentTime();
    player.seekTo(Math.max(0, t + delta));
  };

  const shortcutBindings = useMemo<ShortcutBinding[]>(
    () => [
      shortcutFromRegistry('player.togglePlay', () => playerRef.current?.togglePlay()),
      shortcutFromRegistry('player.speedDown', diminuir),
      shortcutFromRegistry('player.speedUp', aumentar),
      shortcutFromRegistry('pos.alternarVelocidade', alternar),
      shortcutFromRegistry('pos.modoFoco', alternarModoFoco),
      // As setas andam 3 s; com Shift andam uma cena, e quem trata e o EditorFase2,
      // que conhece as cenas e a duracao do corte (`useNavegarPorCena`).
      shortcutFromRegistry('player.seekBackward3s', () => seekRelativo(-SEEK_STEP_SEG)),
      shortcutFromRegistry('player.seekForward3s', () => seekRelativo(SEEK_STEP_SEG)),
    ],
    [diminuir, aumentar, alternar],
  );
  useShortcuts(shortcutBindings, Boolean(corteId));

  if (!projetoId) return <Navigate to="/projetos" replace />;

  const semResposta = [corteQuery, cortesQuery].filter((consulta) => consulta.isError && !consulta.data);
  if (semResposta.length > 0) return <FalhaDaPos consultas={semResposta} />;

  if (!corteId && !cortesQuery.isLoading && cortes.length === 0) {
    return (
      <div className="flex min-h-[calc(100vh-3.5rem)] flex-col items-center justify-center gap-3 p-8 text-center text-fg-2">
        <h1 className="text-titulo text-fg">Este projeto ainda não tem cortes</h1>
        <p className="max-w-md text-corpo">Gere ou importe cortes antes de abrir a fase de cenas.</p>
      </div>
    );
  }

  if (corteQuery.isLoading || cortesQuery.isLoading || !corte) {
    return <CarregandoCenas />;
  }

  function abrirStudio() {
    // Abre tab placeholder SÍNCRONO dentro do click handler — browser não
    // bloqueia pop-up porque é user gesture direto. Depois redireciona com
    // a URL real quando a mutation resolver. Sem `noopener` para conseguir
    // setar `.location.href` no popup. Fallback: navega no mesmo tab.
    const popup = window.open('about:blank', '_blank');
    studioUrl.mutate(undefined, {
      onSuccess: (data) => {
        if (!data.studio_url) {
          popup?.close();
          return;
        }
        if (popup) {
          popup.location.href = data.studio_url;
        } else {
          window.location.href = data.studio_url;
        }
      },
      onError: (erro) => {
        popup?.close();
        notifyToast(
          `Não consegui abrir o Studio: ${mensagemErro(erro, 'erro desconhecido.')}`,
          { tone: 'error' },
        );
      },
    });
  }

  // videoSrc bruto-first (D-368): o PADRAO vem de `resolverVideoFonte` —
  // enquanto o clip_raw existe no disco (`fases.raw`), o player mostra o BRUTO.
  // `!== false` mantem o bruto como padrao enquanto o pipelineStatus nao
  // carregou, pra nao piscar graded antes do primeiro fetch.
  // D-430: o usuario pode sobrepor esse padrao pelo seletor de fonte; a escolha
  // so vale enquanto a fonte existir (`resolverVideoFonteEfetiva`).
  const exportEntry = exportStatusQ.data?.cortes.find((c) => c.corte_id === corte.id);
  const videoPronto = Boolean(pipelineStatus.data?.fases?.encode ?? exportEntry?.video_pronto);
  const brutoDisponivel = pipelineStatus.data?.fases?.raw !== false;
  const videoFonteAutomatica = resolverVideoFonte({ videoPronto, brutoDisponivel });
  const fontes = fontesDisponiveis({
    brutoDisponivel,
    gradedDisponivel: Boolean(pipelineStatus.data?.fases?.grade),
    videoPronto,
  });
  const videoFonte = resolverVideoFonteEfetiva({
    escolhida: fonteEscolhida,
    disponiveis: fontes,
    automatica: videoFonteAutomatica,
  });
  // D-1041: sem nenhuma fonte no disco, o player fica vazio em vez de pedir um
  // arquivo que não existe (`fases` vem carregado quando há `raw === false`).
  const videoSrc = fontes.length === 0
    ? ''
    : videoFonte === 'final'
      ? `${finalVideoUrl(projetoId, corte.id)}?v=${videoBust}`
      : videoFonte === 'raw'
        ? rawVideoBustedUrl(corte.id, videoBust)
        : `${gradedVideoUrl(projetoId, corte.id)}?v=${videoBust}`;

  // D-430: o bruto so some na limpeza do projeto. Quando isso acontece e o
  // usuario precisa retrabalhar o pos, este botao re-extrai o trecho da live.
  const brutoAusente = pipelineStatus.data?.fases?.raw === false;
  const arquivosLimpos = Boolean(projeto.data?.arquivos_limpos);
  const nuncaGerou = nuncaGerouBruto(corte, exportEntry, { brutoAusente, arquivosLimpos });
  const gerandoBruto = gerarBruto.isPending || brutoEmGeracao;

  const aprovadoNaPos = ['aprovado', 'processado'].includes(corte.status);

  function alternarAprovado() {
    atualizarCorte.mutate({ status: aprovadoNaPos ? 'proposto' : 'aprovado' });
  }

  function regerarBruto() {
    confirmacao.executarOuPedir(
      {
        titulo: 'Regerar vídeo bruto',
        descricao:
          'O trecho é reextraído da live. Cenas, layout e metadados já editados são mantidos.',
        detalhe: `Corte ${corte?.numero ?? '?'} · ${corte?.titulo_proposto ?? ''}`,
        confirmLabel: 'Regerar bruto',
      },
      () => gerarBruto.mutate({ refazer_transcricao: false, refazer_cenas: false }),
    );
  }

  // I-025 (freeze player na render): video estavel — pinnedSrc declarado
  // como hook no topo do componente (antes dos early returns); aqui so
  // compomos o valor efetivo apos videoSrc estar resolvido.
  liveSrcRef.current = videoSrc;
  const videoSrcEstavel = pinnedSrc ?? videoSrc;


  const posModals = (
    <>
      <ConfirmDialog
        pedido={confirmacao.pedido}
        onCancel={confirmacao.cancelar}
        onConfirm={confirmacao.confirmar}
      />
      <RenderStepsModal
        open={renderStartModalOpen}
        status={pipelineStatus.data}
        onClose={() => setRenderStartModalOpen(false)}
        onConfirm={startRenderFinal}
      />
      {/* R4: um modal de metadados só na casca — o mesmo de Cortes. */}
      {metadataOpen ? (
        <MetadadosDoCorteModal
          projetoId={projetoId}
          status={exportEntry ?? statusMinimo(corte)}
          statusCorte={corte.status}
          aoFechar={() => setMetadataOpen(false)}
        />
      ) : null}
    </>
  );

  // ── Shell Workbench (Etapa 4): steps no topo do conteúdo da aba, painel
  // CORTES retrátil e o EditorFase2 (player+timeline+painéis de cenas e
  // layout com todos os atalhos) re-hospedado intacto no centro.

  return (
    <>
      <BancadaChrome
        projetoId={projetoId}
        tituloLive={projeto.data?.titulo_live ?? 'Live'}
        cortes={cortes}
        corte={corte}
        exportStatus={exportStatusQ.data?.cortes ?? []}
        caminhoDoCorte={(item) => postProductionPath(projetoId, item.id, forcePhase2)}
        sub={[
          `${cenas.length} cenas`,
          payload.formato,
          renderFinalRunning ? `render ${renderFinalProgress}%` : videoPronto ? 'render pronto' : 'render pendente',
        ]
          .filter(Boolean)
          .join(' · ')}
        fire={corte.is_fire}
        sujo={false}
        salvando={false}
        brutoPronto={!brutoAusente}
        brutoOcupado={gerandoBruto}
        // O botão do topo diz "Regerar bruto": ele regera o BRUTO. Estava
        // ligado ao render final — um verbo, outra ação.
        onGerarBruto={nuncaGerou ? undefined : regerarBruto}
        onToggleFire={() => alternarFire.mutate()}
        fireOcupado={alternarFire.isPending}
        onAprovar={alternarAprovado}
        barra={{
          // D-746: um verbo por botão. O primário renderiza, e só ele; o
          // veredito é um par separado e reversível; Enter não dispara GPU.
          veredito: {
            aprovado: aprovadoNaPos,
            ocupado: atualizarCorte.isPending,
            onAlternar: alternarAprovado,
          },
          primario: montarPrimarioDaPos({
            rodando: renderFinalRunning,
            progresso: renderFinalProgress,
            videoPronto, brutoAusente, arquivosLimpos,
            nuncaGerou, gerandoBruto,
            planoValidado: corte.cenas_validadas === 1,
            onRenderizar: renderizarFinal,
            onValidar: validarOPlano,
            validando,
            onIrAoEditor: () => navigate(rawEditorPath(projetoId, corte.id)),
          }),
        }}
      />

      <div className="flex h-full min-h-0 flex-col overflow-hidden">

        {exportEntry && !foco ? (
          // D-746: a mesma tira da lista de Cortes — o operador não precisa
          // voltar à lista para saber se o corte tem capa e metadados. O
          // painel de fases do render continua: ele diz o que ESTA execução
          // roda; a tira diz o estado do corte.
          <div className="flex flex-wrap items-center gap-2.5 px-0.5 pb-2">
            <TiraDoCorteAp tira={montarTira(exportEntry, corte.status)} />
            <span className="flex-1" />
            <NotaDoBruto projetoId={projetoId} corteId={corte.id} brutoPronto={!brutoAusente} />
            <Button
              type="button"
              variant="secundario"
              size="pq"
              onClick={() => setMetadataOpen(true)}
              title="Metadados do corte — abre aqui, sem sair da Pós"
            >
              <Icon name="tags" />
              Metadados
            </Button>
          </div>
        ) : null}

        <div className="min-h-0 flex-1">
          <EditorFase2
            videoSrc={videoSrcEstavel}
            modoLabel="Cenas"
            corte={corte}
            cenas={cenas}
            formato={payload.formato}
            paleta={payload.paleta}
            playerRef={playerRef}
            relogio={relogio}
            onSeek={(seg) => playerRef.current?.seekTo(seg)}
            onCenasChange={setCenas}
            onAbrirStudio={abrirStudio}
            abrindoStudio={studioUrl.isPending}
            velocidade={velocidade}
          />
        </div>
      </div>

      {posModals}
    </>
  );
}

