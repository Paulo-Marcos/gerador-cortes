import { mensagemErro } from '@/lib/mensagemErro';
import type { Corte, StatusCorte, StatusExportCorte } from '@/types/models';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { estaAprovado, estaNoAr } from '@/lib/statusDoCorte';
import { moverCorte } from '@/features/editor/useCortes';
import { estadoDaLinha } from './acoesDaLinha';
import type { LinhaDoCorte } from './leituraDoMapa';
import type { ProximaAcao } from './rodapeDoWorkspace';

// ─────────────────────────────────────────────────────────────
// A lista de cortes do Workspace.
//
// Extraída de `ProjetoDetalhePage` em D-599. A lista NASCE dos cortes do
// projeto e só depois é enriquecida com o status de export — nunca o
// contrário. A inversão parece inofensiva e não é: corte recém-proposto
// ainda não tem linha em `export/status`, então partir do export faz a
// live com 7 cortes aparecer vazia. (Foi exatamente o que aconteceu na
// primeira versão da tela nova, o que é a melhor prova de que a regra
// precisava sair de dentro de um componente.)
// ─────────────────────────────────────────────────────────────

/** Todos os cortes (inclusive `proposto`), com os dados de export quando existem. */
export function mesclarCortesComExport(
  cortes: Corte[],
  statusExport: StatusExportCorte[],
): StatusExportCorte[] {
  const statusMap = new Map(statusExport.map((c) => [c.corte_id, c]));
  return cortes.map((c) => {
    const s = statusMap.get(c.id);
    if (s) return s;
    const videoPronto = !!(c.is_pos_producao === 1);
    return statusExportPendente({
      corte_id: c.id,
      numero: c.numero,
      titulo: c.titulo_proposto,
      raw_pronto: !!c.arquivo_clip_path,
      grade_pronta: videoPronto,
      overlays_prontos: videoPronto,
      video_pronto: videoPronto,
      youtube_url_publicado: c.youtube_url_publicado ?? '',
      youtube_scheduled_at: c.youtube_scheduled_at ?? '',
    });
  });
}

export type AcaoDaTecla = 'aprovar' | 'devolver' | 'riscar' | 'descer' | 'subir' | 'explicar';

/**
 * A triagem pelo teclado na linha focada do Workspace (D-746, D-842).
 *
 * A alterna: aprova o proposto e devolve a proposto o aprovado. R risca o
 * corte, sem diálogo (D-1096): o riscado guarda a proposta e o trabalho, e
 * o aviso traz o Desfazer. J/K andam entre as
 * linhas. W abre o porquê da IA e a nota dela (D-886). Sem corte carregado
 * (`status` indefinido), só a navegação vale.
 */
export function acaoDaTeclaNaLinha(
  tecla: string,
  status: StatusCorte | undefined,
): AcaoDaTecla | null {
  switch (tecla.toLowerCase()) {
    // D-865: J anterior (sobe), K próximo (desce) — o sentido do editor.
    case 'j':
      return 'subir';
    case 'k':
      return 'descer';
    case 'a':
      if (status === 'proposto') return 'aprovar';
      if (status && estaAprovado(status)) return 'devolver';
      return null;
    case 'r':
      return status ? 'riscar' : null;
    case 'w':
      return status ? 'explicar' : null;
    default:
      return null;
  }
}

/**
 * D-866: o subtítulo do Workspace. Os quatro cartões de números saíram (a
 * trilha conta Cortes, Pós e Publicado); o que só eles diziam — agendados e
 * o disco — passa a morar aqui, ao lado do que o subtítulo já contava.
 */
export function subDoWorkspace(n: {
  duracao: string;
  cortes: number;
  fires: number;
  publicados: number;
  agendados: number;
  arquivosLimpos: boolean;
  /** O vídeo da live ainda não chegou (esperando, baixando ou o download falhou). */
  semVideo?: boolean;
  /** RN-69: nasceu de um roteiro, e não de uma live. */
  montado?: boolean;
}): string {
  return [
    `${n.duracao} de ${n.montado ? 'vídeo' : 'live'}`,
    `${n.cortes} cortes`,
    `${n.fires} fire`,
    n.publicados > 0 ? `${n.publicados} no ar` : 'nenhum no ar',
    ...(n.agendados > 0 ? [`+${n.agendados} ${n.agendados === 1 ? 'agendado' : 'agendados'}`] : []),
    discoDaLive(n.arquivosLimpos, n.semVideo, n.montado),
  ].join(' · ');
}

function discoDaLive(arquivosLimpos: boolean, semVideo = false, montado = false): string {
  if (arquivosLimpos) return 'mídia pesada apagada';
  if (semVideo) return montado ? 'vídeo ainda não montado' : 'vídeo ainda não baixado';
  return 'bruto guardado em disco';
}

/** O subtítulo sem a live ou sem a lista: "0 cortes" afirmaria o que ninguém sabe. */
export function subSemDados(temLive: boolean, falhou: boolean): string {
  if (!falhou) return 'carregando a live…';
  return temLive ? 'sem a lista de cortes' : 'sem os dados da live';
}

/** A linha entra na lista? Busca por título ou número e, com o filtro "No ar"
 *  (aonde a etapa Publicado da trilha leva, D-866), só o que está no ar. */
export function linhaPassaNoFiltro(
  status: StatusExportCorte,
  termo: string,
  soNoAr: boolean,
): boolean {
  if (soNoAr && !estaNoAr(status)) return false;
  return (
    !termo ||
    (status.titulo ?? '').toLowerCase().includes(termo) ||
    String(status.numero).includes(termo)
  );
}

/** O valor de `?riscados=` que os traz para a lista. Sem ele, a tela os esconde. */
export const RISCADOS_A_VISTA = 'visiveis';

/**
 * Riscado sai da lista e do mapa até o operador pedir (RN-05), e a contagem diz quantos.
 * Vale o que a linha MOSTRA: rejeitado que consta no YouTube é "No ar", e fica.
 */
export function separarOsRiscados<L extends LinhaDoCorte>(
  linhas: L[],
  aVista: boolean,
): { linhas: L[]; riscados: number } {
  const vivas = linhas.filter((l) => estadoDaLinha(l.corte, l.status) !== 'rejeitado');
  return { linhas: aVista ? linhas : vivas, riscados: linhas.length - vivas.length };
}

/** O verbo do botão e quantos ele traz ou leva: "Mostrar 2 riscados", "Ocultar 1 riscado". */
export function rotuloDosRiscados(total: number, aVista: boolean): string {
  return `${aVista ? 'Ocultar' : 'Mostrar'} ${total} ${total === 1 ? 'riscado' : 'riscados'}`;
}

/**
 * D-1032: consulta em erro e sem lista em cache NÃO é "live sem cortes" — essa
 * leitura oferecia "Analisar com a IA", que soma cortes aos existentes. Com a
 * lista já em cache, o refetch falho não derruba a tela.
 */
export function falhaDaConsulta(q: {
  isError: boolean;
  data?: unknown;
  error: unknown;
  refetch: () => unknown;
}) {
  if (!q.isError || q.data) return null;
  return {
    mensagem: mensagemErro(q.error, 'Não consegui carregar os cortes.'),
    tentarDeNovo: () => void q.refetch(),
  };
}

/** A live sem cortes que ainda não pode ser analisada: o que a lista diz no lugar do convite. */
const VAZIA_SEM_ANALISE: Partial<Record<ProximaAcao['tipo'], string>> = {
  carregando: 'Esta live ainda não tem cortes',
  preparando: 'Os cortes vêm depois do download e da transcrição',
  analisando: 'Os cortes aparecem aqui quando a análise terminar',
  erro: 'Esta live parou antes de ter cortes',
  'sem-corte': 'Este vídeo ficou sem corte. Crie um em "Novo corte"',
};

/** Lista vazia: diz por quê, e só oferece analisar quando a live não tem
 *  corte nenhum — não quando a busca, o filtro "No ar" ou o riscado esconderam todos — e
 *  o rodapé também oferece: antes da transcrição não há o que analisar. */
export function listaVaziaDoWorkspace(
  busca: string,
  soNoAr: boolean,
  carregados = true,
  riscadosOcultos = 0,
  passo: ProximaAcao['tipo'] = 'analisar',
  montado = false,
) {
  // D-1038: sem lista e sem falha é a espera (primeira carga, ou "Tentar de novo"
  // em voo: o TanStack volta a `pending` sem erro), nunca "sem cortes".
  if (!carregados) return { texto: 'Carregando os cortes…', ofereceAnalise: false };
  if (soNoAr) return { texto: 'Nenhum corte no ar ainda', ofereceAnalise: false };
  if (busca) return { texto: 'Nenhum corte com esse termo', ofereceAnalise: false };
  if (riscadosOcultos > 0) return { texto: 'Todos os cortes desta live estão riscados', ofereceAnalise: false };
  if (montado && passo === 'preparando') return { texto: 'O corte aparece aqui quando a montagem terminar', ofereceAnalise: false };
  if (montado && passo === 'erro') return { texto: 'A montagem parou antes de ter um corte', ofereceAnalise: false };
  const espera = VAZIA_SEM_ANALISE[passo];
  if (espera) return { texto: espera, ofereceAnalise: false };
  return { texto: 'Esta live ainda não tem cortes', ofereceAnalise: true };
}

/**
 * O lote age sobre o que se VÊ. Selecionar, buscar ou filtrar ("No ar") e
 * depois aprovar/devolver agia também nos cortes que a busca ou o filtro
 * esconderam — o "N selecionados" contava quem não estava na tela.
 */
export function selecionadosVisiveis(
  selecionados: ReadonlySet<string>,
  linhas: ReadonlyArray<{ status: { corte_id: string } }>,
): Set<string> {
  return new Set(linhas.map((l) => l.status.corte_id).filter((id) => selecionados.has(id)));
}

/** Os cortes sobre os quais o lote age: selecionados E visíveis. */
export function alvosDoLote<C extends { id: string }>(
  cortes: C[],
  selecao: ReadonlySet<string>,
  linhas: ReadonlyArray<{ status: { corte_id: string } }>,
): C[] {
  const visiveis = selecionadosVisiveis(selecao, linhas);
  return cortes.filter((c) => visiveis.has(c.id));
}

/** ▲/▼ trocam o corte com o vizinho na ordem da LIVE; com a lista filtrada o
 *  vizinho pode estar escondido, e o clique reordenaria às cegas. */
export function podeReordenar(busca: string, soNoAr: boolean): boolean {
  return !soNoAr && busca.trim() === '';
}

/**
 * A nova ordem da live quando a linha troca com a vizinha que se VÊ. Entre as duas pode
 * haver riscado oculto: um passo só trocaria com ele, e o clique pareceria não fazer nada.
 */
export function moverEntreAsVisiveis(
  cortes: ReadonlyArray<{ id: string }>,
  linhas: ReadonlyArray<{ status: { corte_id: string } }>,
  corteId: string,
  delta: -1 | 1,
): string[] | null {
  const posicao = (id: string | undefined) => cortes.findIndex((c) => c.id === id);
  const naLista = linhas.findIndex((l) => l.status.corte_id === corteId);
  const vizinho = posicao(linhas[naLista + delta]?.status.corte_id);
  if (naLista < 0 || vizinho < 0) return null;
  let ordem = cortes.map((c) => c.id);
  for (let falta = Math.abs(vizinho - posicao(corteId)); falta > 0; falta -= 1) {
    ordem = moverCorte(ordem.map((id) => ({ id })), corteId, delta) ?? ordem;
  }
  return ordem;
}

/** Desliga o filtro "No ar" sem perder o resto da URL. */
export function semFiltroNoAr(parametros: URLSearchParams): URLSearchParams {
  const resto = new URLSearchParams(parametros);
  resto.delete('filtro');
  return resto;
}

/**
 * D-1096: "Refazer transcrição" re-sincroniza os riscados também, para o corte
 * trazido de volta ter a legenda nova ("Gerar pula, Refazer inclui"). A conta do
 * diálogo diz os cortes que ficam; os riscados aparecem à parte.
 */
export function descricaoDoRefazerTranscricao(cortes: readonly Pick<Corte, 'status'>[]): string {
  const ficam = cortes.filter((c) => c.status !== 'rejeitado').length;
  const sincronizados = ficam === 1 ? 'o corte é re-sincronizado' : `os ${ficam} cortes são re-sincronizados`;
  const eOsRiscados = ficam < cortes.length ? ' Os riscados também, para voltarem com a legenda nova.' : '';
  return `As legendas são baixadas de novo e ${sincronizados} com elas.${eOsRiscados}`;
}
