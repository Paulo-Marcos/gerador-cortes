import { useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useConfirmacao } from '@/components/ui/confirm-dialog';
import { useToast } from '@/components/ui/toaster';
import {
  alvosDoLote,
  descricaoDoRefazerTranscricao,
  falhaDaConsulta,
  linhaPassaNoFiltro,
  mesclarCortesComExport,
  moverEntreAsVisiveis,
  RISCADOS_A_VISTA,
  selecionadosVisiveis,
  semFiltroNoAr,
  separarOsRiscados,
  subDoWorkspace,
  subSemDados,
} from '@/features/projeto-detalhe/cortesDoWorkspace';
import { acoesDoWorkspace } from '@/features/projeto-detalhe/acoesDoWorkspace';
import {
  barraDoWorkspace,
  chipDaProntidao,
  pedidoAprovarPropostos,
  proximaAcaoDaLive,
  statusComProgresso,
} from '@/features/projeto-detalhe/rodapeDoWorkspace';
import { avaliarProntidaoPublicacao } from '@/features/projeto-detalhe/prontidaoPublicacao';
import { useCortesProjeto, useReordenarCortes } from '@/features/editor/useCortes';
import {
  useAbrirPastaProjeto,
  useAnalisarDesviosTodos,
  useExportStatus,
  useLiberarPublicacao,
  useMarcarPublicadoYouTube,
  useProjeto,
  useProjetoProgressoWS,
  useRefazerTranscricao,
  useUploadYouTube,
} from '@/features/projeto-detalhe/useProjetoDetalhe';
import { useAnaliseClaudeEmAndamento } from '@/features/diarizacao/useDiarizacao';
import { emAnalise } from '@/features/projetos/statusMaps';
import { useWarmupWaveforms } from '@/hooks/useWarmupWaveforms';
import type { ProviderIA } from '@/lib/providerIa';
import { ESCRITA_DA_TELA, useParametrosDaUrl } from '@/shared/url/useParametrosDaUrl';
import { resolveThumbUrl } from '@/lib/api';
import { cortesApi } from '@/features/editor/api/cortes';
import { estaAgendado, estaNoAr, passouPelaRevisao } from '@/lib/statusDoCorte';
import { formatarDuracao } from '@/lib/utils';
import type { Corte, DestinoPublicacao, StatusExportCorte } from '@/types/models';
import { estaRiscado } from '@/features/editor/riscarCorte';
import { useCanalVisto } from '@/features/channels/canalVisto';
import { filtroNoArLigado } from '@/upgrade/trilhaDaLive';
import { useDefinirChrome } from '@/upgrade/UpgradeChrome';
import { mensagemErro } from '@/lib/mensagemErro';
import type { CorteFiltro } from './WorkspaceProjetoPage';
import { avisoDoRefazerTranscricao } from './avisoDoProgresso';
import { avisoDoEnvio, tratarFalhaDoEnvio } from './envioSemCapa';
import { useChegadaNoRiscado } from './useFocoDaLinhaNaUrl';
import { useHorarioSugerido } from './useHorarioSugerido';

// D-729: o container de WorkspaceProjetoPage — estado, efeitos e ações. A view, em
// WorkspaceProjetoPage.tsx, só desenha o que este hook devolve.
/** D-867: abrir a pasta saiu da tela para o "Mais" do cabeçalho; o aviso de
 *  erro, que morava no botão, vem junto. */
function useAbrirPastaDoProjeto(id: string) {
  const abrirPasta = useAbrirPastaProjeto();
  const { notify } = useToast();
  return {
    abrindo: abrirPasta.isPending,
    abrir: () =>
      abrirPasta.mutate(id, {
        onError: (erro) =>
          notify(erro instanceof Error ? erro.message : 'Não consegui abrir a pasta.', {
            tone: 'error',
          }),
      }),
  };
}

/**
 * D-870 (achado da pr-audit): o hook é reaproveitado entre as rotas, e uma
 * confirmação aberta numa live sobrevivia à troca para outra — "Aprovar os 3
 * propostos" da live A podia ser confirmado já na tela da live B. Trocou de
 * live, a confirmação pendente cai.
 */
function useConfirmacaoDaLive(id: string) {
  const confirmacao = useConfirmacao();
  const [daLive, setDaLive] = useState(id);
  if (daLive !== id) {
    setDaLive(id);
    confirmacao.cancelar();
  }
  return confirmacao;
}

/**
 * A URL da lista. D-1236 (§8.2): a busca mora em `?busca=`, e recarregar ou colar o link a
 * mantêm. Tudo o que a tela escreve vai marcado: não é uma chegada, e o foco da linha por
 * `?corte=` fica onde está. Os riscados à vista moram em `?riscados=`, ao lado do "No ar".
 */
function useUrlDaLista(cortes: Corte[] | undefined) {
  const [, definir] = useSearchParams();
  const [parametros, gravar] = useParametrosDaUrl();
  const setParametros = (proximo: (atuais: URLSearchParams) => URLSearchParams) =>
    definir(proximo, { state: ESCRITA_DA_TELA });
  const setBusca = (texto: string) => gravar({ busca: texto }, { digitando: true, semNovaChegada: true });
  const riscadosAVista = parametros.get('riscados') === RISCADOS_A_VISTA;
  const alternarRiscados = () =>
    gravar({ riscados: riscadosAVista ? null : RISCADOS_A_VISTA }, { semNovaChegada: true });
  // Troca o passo do histórico: o voltar leva ao Fire de onde se veio, e não à lista sem o corte.
  // Sem a marca da tela, porque é a mesma chegada: a linha toma o foco até de quem o tem (a seta "Voltar").
  useChegadaNoRiscado(cortes, riscadosAVista, () =>
    definir((atuais) => new URLSearchParams([...atuais, ['riscados', RISCADOS_A_VISTA]]), { replace: true }),
  );
  return { parametros, setParametros, busca: parametros.get('busca') ?? '', setBusca, riscadosAVista, alternarRiscados };
}

export function useWorkspaceProjeto() {
  const { id = '' } = useParams<{ id: string }>();
  const { notify } = useToast();

  const projeto = useProjeto(id);
  const cortesQuery = useCortesProjeto(id);
  const exportStatus = useExportStatus(id);
  const progresso = useProjetoProgressoWS(id);
  const analiseEmVoo = useAnaliseClaudeEmAndamento(id);

  const pasta = useAbrirPastaDoProjeto(id);
  const refazerTranscricao = useRefazerTranscricao(id);
  const analisarDesviosTodos = useAnalisarDesviosTodos(id);
  const confirmacao = useConfirmacaoDaLive(id);
  const reordenar = useReordenarCortes(id);
  const uploadYoutube = useUploadYouTube();
  const marcarPublicado = useMarcarPublicadoYouTube();
  const liberarPublicacao = useLiberarPublicacao();

  const [analiseAberta, setAnaliseAberta] = useState(false);
  const [auditoriaAberta, setAuditoriaAberta] = useState(false);
  const [publicarAberto, setPublicarAberto] = useState(false);
  const [tiktokAberto, setTiktokAberto] = useState(false);
  const [novoCorteAberto, setNovoCorteAberto] = useState(false);
  const [enviandoId, setEnviandoId] = useState<string | null>(null);
  const [informarUrlDe, setInformarUrlDe] = useState<StatusExportCorte | null>(null);
  // D-746: publicar é público e irreversível — o clique na linha abre a
  // conferência (canal, título, capa, agendar), e só ela envia.
  const [publicarDe, setPublicarDe] = useState<StatusExportCorte | null>(null);
  const [agendarEm, setAgendarEm] = useHorarioSugerido(publicarDe);
  // RN-31: o canal da conferência, que o envio compara com o ativo antes de subir.
  const canalAtivo = useCanalVisto(publicarDe !== null).canal ?? undefined;
  const capaParaPublicar = publicarDe ? (resolveThumbUrl(id, publicarDe.thumbnail_path) ?? undefined) : undefined;
  const [urlManual, setUrlManual] = useState('');
  const [liberarDe, setLiberarDe] = useState<StatusExportCorte | null>(null);
  // D-746: com mais de um destino publicado, "Liberar" soltava sempre o
  // primeiro. Agora o operador escolhe qual.
  const [destinoALiberar, setDestinoALiberar] = useState<DestinoPublicacao | null>(null);
  // D-866: a etapa Publicado da trilha abre o Workspace com o filtro "No ar".
  // Ele mora na URL para o link da trilha chegar filtrado e o voltar desfazer.
  // D-1236: a busca da lista mora lá também.
  const { parametros, setParametros, busca, setBusca, riscadosAVista, alternarRiscados } = useUrlDaLista(cortesQuery.data);
  const soNoAr = filtroNoArLigado(parametros.toString());
  const tirarFiltroNoAr = () => setParametros(semFiltroNoAr);
  const cortes = useMemo(() => cortesQuery.data ?? [], [cortesQuery.data]);
  // A lista sai dos CORTES e recebe o export por cima (ver `cortesDoWorkspace`):
  // corte proposto ainda não tem linha em export/status, e partir do export
  // faria a live inteira parecer vazia.
  const statusList = useMemo(
    () => mesclarCortesComExport(cortes, exportStatus.data?.cortes ?? []),
    [cortes, exportStatus.data],
  );

  // Warmup dos proxies/waveforms (F-062): entrar no editor depois disso
  // mostra a timeline na hora, em vez de esperar o áudio ser preparado.
  useWarmupWaveforms(
    useMemo(() => cortes.map((c) => c.id), [cortes]),
    cortes.length > 0,
  );

  const porId = useMemo(() => new Map(cortes.map((c) => [c.id, c])), [cortes]);
  const prontidao = useMemo(
    () => avaliarProntidaoPublicacao(statusList, porId),
    [statusList, porId],
  );

  const { linhas, riscados } = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    const achadas: CorteFiltro[] = statusList
      .map((status) => ({ status, corte: porId.get(status.corte_id) }))
      .filter(({ status }) => linhaPassaNoFiltro(status, termo, soNoAr));
    return separarOsRiscados(achadas, riscadosAVista);
  }, [statusList, porId, busca, soNoAr, riscadosAVista]);

  // RN-05: riscado não conta. Com ele fora da lista, o resumo não pode somá-lo.
  const vivos = useMemo(() => cortes.filter((c) => !estaRiscado(c)), [cortes]);
  const fires = vivos.filter((c) => c.is_fire).length;
  const publicados = statusList.filter((s) => estaNoAr(s)).length;
  const agendados = statusList.filter((s) => estaAgendado(s)).length;
  // O "pronto" do mapa é o da etapa Revisão, sobre os cortes que ele desenha.
  const limpa = Boolean(projeto.data?.arquivos_limpos);
  const prontosNoMapa = linhas.filter(({ status }) => passouPelaRevisao(status, limpa)).length;

  // D-746: numa live de 14 cortes a triagem era dezenas de cliques. Seleção
  // em lote + A/R na linha focada. "Devolver" nunca apaga: tira a aprovação.
  const [selecao, setSelecionados] = useState<Set<string>>(() => new Set());
  const selecionados = useMemo(() => selecionadosVisiveis(selecao, linhas), [selecao, linhas]);
  const [emLote, setEmLote] = useState(false);
  const alternarSelecao = (corteId: string) =>
    setSelecionados((atual) => {
      const proximo = new Set(atual);
      if (proximo.has(corteId)) proximo.delete(corteId);
      else proximo.add(corteId);
      return proximo;
    });

  /** Sem `todos`, age sobre a seleção visível; com `todos` (o rodapé), sobre a
   *  live inteira — e aí não mexe na seleção manual (decisão do Paulo). */
  async function aplicarEmLote(acao: 'aprovar' | 'devolver', todos?: Corte[]) {
    const alvos = todos ?? alvosDoLote(cortes, selecao, linhas);
    const elegiveis = alvos.filter((c) =>
      acao === 'aprovar' ? c.status === 'proposto' : ['aprovado', 'processado'].includes(c.status),
    );
    if (elegiveis.length === 0) {
      notify(
        acao === 'aprovar'
          ? 'Nenhum dos selecionados está proposto — nada a aprovar.'
          : 'Nenhum dos selecionados está aprovado — nada a devolver.',
        { tone: 'info' },
      );
      return;
    }
    setEmLote(true);
    const resultados = await Promise.allSettled(
      elegiveis.map((c) =>
        acao === 'aprovar'
          ? cortesApi.aprovarCorte(c.id)
          : cortesApi.atualizarCorte(c.id, { status: 'proposto' }),
      ),
    );
    setEmLote(false);
    const falhas = resultados.filter((r) => r.status === 'rejected').length;
    const feitos = elegiveis.length - falhas;
    const verbo = acao === 'aprovar' ? 'aprovado' : 'devolvido';
    notify(
      falhas
        ? `${feitos} ${verbo}(s), ${falhas} falharam — confira os que ficaram marcados.`
        : `${feitos} corte(s) ${verbo}(s).`,
      { tone: falhas ? 'warning' : 'success' },
    );
    if (!falhas && !todos) setSelecionados(new Set());
    atualizarTudo();
  }

  function atualizarTudo() {
    void projeto.refetch();
    void exportStatus.refetch();
    void cortesQuery.refetch();
  }

  function mover(corteId: string, delta: -1 | 1) {
    const novaOrdem = moverEntreAsVisiveis(cortes, linhas, corteId, delta);
    if (novaOrdem) reordenar.mutate(novaOrdem);
  }

  function enviarYoutube(corteId: string, scheduledAt: string | null = null, semCapa = false) {
    setEnviandoId(corteId);
    uploadYoutube.mutate(
      { corteId, body: { scheduled_at: scheduledAt, sem_capa: semCapa }, canal: canalAtivo },
      {
        onSuccess: (data) => {
          notify(...avisoDoEnvio(porId.get(corteId)?.numero, data.mensagem));
          atualizarTudo();
        },
        onError: (error) =>
          tratarFalhaDoEnvio(error, {
            numero: porId.get(corteId)?.numero, avisar: notify, perguntar: confirmacao.executarOuPedir, enviarSemCapa: () => enviarYoutube(corteId, scheduledAt, true),
          }),
        onSettled: () => setEnviandoId(null),
      },
    );
  }

  function confirmarUrlManual() {
    if (!informarUrlDe) return;
    const url = urlManual.trim();
    // D-746: URL vazia ou de outro site fazia o botão não fazer nada.
    if (!url) {
      notify('Cole a URL do vídeo no YouTube.', { tone: 'warning' });
      return;
    }
    if (!/^https?:\/\/(www\.|m\.)?(youtube\.com|youtu\.be)\//i.test(url)) {
      notify('Isso não parece uma URL do YouTube (youtube.com ou youtu.be).', { tone: 'warning' });
      return;
    }
    marcarPublicado.mutate(
      { corteId: informarUrlDe.corte_id, body: { youtube_url: url } },
      {
        onSuccess: (data) => {
          notify(data.mensagem || 'Vídeo confirmado no YouTube.', { tone: 'success' });
          setInformarUrlDe(null);
          setUrlManual('');
          atualizarTudo();
        },
        onError: (error) =>
          notify(mensagemErro(error, 'Falha ao confirmar vídeo no YouTube.'), {
            tone: 'error',
          }),
      },
    );
  }

  function confirmarLiberar(destino: DestinoPublicacao) {
    if (!liberarDe) return;
    liberarPublicacao.mutate(
      { corteId: liberarDe.corte_id, body: { destino } },
      {
        onSuccess: (data) => {
          notify(data.mensagem, { tone: data.video_pronto ? 'success' : 'warning' });
          setLiberarDe(null);
          atualizarTudo();
        },
        onError: (error) =>
          notify(mensagemErro(error, 'Falha ao liberar a publicação.'), {
            tone: 'error',
          }),
      },
    );
  }

  // D-746: re-sincroniza TODOS os cortes, riscados inclusive (D-1096) — pede
  // confirmação, como o "Gerar trechos" já pedia.
  function dispararRefazerTranscricao() {
    confirmacao.executarOuPedir(
      {
        titulo: 'Refazer a transcrição',
        detalhe: dados?.titulo_live,
        descricao: descricaoDoRefazerTranscricao(cortes),
        confirmLabel: 'Refazer transcrição',
      },
      refazerTranscricaoConfirmado,
    );
  }

  function refazerTranscricaoConfirmado() {
    refazerTranscricao.mutate(undefined, {
      onSuccess: (data) =>
        notify(
          avisoDoRefazerTranscricao(data),
          { tone: 'success' },
        ),
      onError: (error) =>
        notify(mensagemErro(error, 'Falha ao refazer transcrição.'), {
          tone: 'error',
        }),
    });
  }

  function dispararTrechosTodos(provider: ProviderIA) {
    const nome = provider === 'gemini' ? 'Gemini' : 'Claude';
    confirmacao.executarOuPedir(
      {
        titulo: `Gerar trechos a remover com o ${nome}`,
        detalhe: 'Todos os cortes deste projeto',
        descricao:
          'A operação roda em segundo plano, corte a corte (pode levar minutos) — os desvios ' +
          'encontrados vão aparecendo aos poucos. Os trechos já marcados NÃO são removidos: ' +
          'esta ação só ACRESCENTA.',
        confirmLabel: `Gerar com ${nome}`,
      },
      () => analisarDesviosTodos.disparar(provider),
    );
  }

  const dados = projeto.data;
  // Pela mutação desta aba OU pelo status do projeto: a análise disparada em
  // outra aba (ou antes de um F5) também tem de aparecer.
  const analisando = analiseEmVoo || emAnalise(dados);
  const duracao = dados?.duracao_segundos ? formatarDuracao(dados.duracao_segundos) : '—';

  // O resumo da live: o subtítulo da linha do topo e a linha embaixo do título da tela.
  const resumo = dados && cortesQuery.data
    ? subDoWorkspace({ duracao, cortes: vivos.length, fires, publicados, agendados, arquivosLimpos: Boolean(dados.arquivos_limpos), semVideo: !dados.arquivo_video_path, montado: Boolean(dados.video_montado) })
    : subSemDados(Boolean(dados), projeto.isError || cortesQuery.isError);

  const navigate = useNavigate();
  const proxima = proximaAcaoDaLive({
    cortes,
    statusList,
    prontidao,
    arquivosLimpos: Boolean(dados?.arquivos_limpos),
    carregando: !dados || dados.id !== id || !cortesQuery.data,
    analisando,
    statusDoProjeto: statusComProgresso(dados?.status, progresso), montado: Boolean(dados?.video_montado),
  });
  useDefinirChrome(
    {
      titulo: dados?.titulo_live || 'Workspace do projeto',
      sub: resumo,
      rotulos: [dados?.titulo_live ?? 'live'],
      acoes: acoesDoWorkspace({
        youtubeUrl: dados?.youtube_url,
        temCortes: cortes.length > 0, montado: Boolean(dados?.video_montado),
        listaIndisponivel: !cortesQuery.data,
        abrindoPasta: pasta.abrindo,
        refazendoTranscricao: refazerTranscricao.isPending,
        novoCorte: () => setNovoCorteAberto(true),
        reanalisar: () => setAnaliseAberta(true),
        refazerTranscricao: dispararRefazerTranscricao,
        auditar: () => setAuditoriaAberta(true),
        abrirPasta: pasta.abrir,
      }),
      estado: cortesQuery.data ? chipDaProntidao(prontidao) : undefined,
      // D-870: o próximo passo da live no rodapé, como no editor.
      barra: barraDoWorkspace(proxima, {
        analisar: () => setAnaliseAberta(true),
        aprovarPropostos: (n) =>
          confirmacao.executarOuPedir(pedidoAprovarPropostos(n), () => void aplicarEmLote('aprovar', cortes)),
        renderizar: (corte) => navigate(`/projetos/${id}/post-production?corte=${corte}`),
        publicar: () => setPublicarAberto(true),
      }),
    },
    [
      id, dados?.titulo_live, dados?.youtube_url, dados?.arquivos_limpos, Boolean(dados?.video_montado),
      resumo,
      cortes.length,
      vivos.length, fires, publicados, agendados,
      prontidao, cortes,
      pasta.abrindo, refazerTranscricao.isPending, cortesQuery.isError, Boolean(cortesQuery.data),
      // O passo é recriado a cada render: a chave estável evita republicar
      // a casca sem fim (efeito → casca → render → passo novo → efeito).
      JSON.stringify(proxima),
    ],
  );

  return { agendarEm, alternarSelecao, analisando, analisarDesviosTodos, analiseAberta, aplicarEmLote, atualizarTudo, auditoriaAberta, busca, canalAtivo, capaParaPublicar, confirmacao, confirmarLiberar, confirmarUrlManual, cortes, dados, destinoALiberar, dispararTrechosTodos, emLote, enviandoId, enviarYoutube, cortesCarregados: Boolean(cortesQuery.data), falhaDosCortes: falhaDaConsulta(cortesQuery), prontosNoMapa: cortesQuery.data ? prontosNoMapa : null, passo: proxima.tipo, fires, id, informarUrlDe, liberarDe, linhas, mover, novoCorteAberto, progresso, prontidao, publicarAberto, publicarDe, reordenar, resumo, riscados: { total: riscados, aVista: riscadosAVista, alternar: alternarRiscados }, selecionados, setAgendarEm, setAnaliseAberta, setAuditoriaAberta, setBusca, setDestinoALiberar, setInformarUrlDe, setLiberarDe, setNovoCorteAberto, setPublicarAberto, setPublicarDe, setSelecionados, setTiktokAberto, setUrlManual, soNoAr, statusList, tiktokAberto, tirarFiltroNoAr, urlManual };
}
