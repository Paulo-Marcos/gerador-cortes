import type { Corte, StatusExportCorte, CenaRemotion, CenasRemotionPayload } from '@/types/models';

export function finalReviewPath(projetoId: string, corteId: string): string {
  return `/projetos/${projetoId}/final-review?corte=${corteId}`;
}

/** D-1051: a linha do corte na live; o Workspace a traz à vista e põe o foco nela. */
export function linhaDoCortePath(projetoId: string, corteId: string): string {
  return `/projetos/${projetoId}?corte=${corteId}`;
}

/** `pontoSeg` (tempo da live) abre o vídeo nesse instante, e não no início do corte (D-1344). */
export function rawEditorPath(projetoId: string, corteId: string, pontoSeg?: number): string {
  const ponto = pontoSeg === undefined ? '' : `&ponto=${pontoSeg}`;
  return `/projetos/${projetoId}/cortes/${corteId}?fase=1${ponto}`;
}

/** RN-56: a fase 1 aberta na pergunta do som, onde se acerta a webcam à mão. */
export function somDoCortePath(projetoId: string, corteId: string, pontoSeg?: number): string {
  return `${rawEditorPath(projetoId, corteId, pontoSeg)}&pergunta=som`;
}

export function postProductionPath(
  projetoId: string,
  corteId: string,
  forcePhase2 = false,
): string {
  return `/projetos/${projetoId}/post-production?corte=${corteId}${forcePhase2 ? '&fase=2' : ''}`;
}

/** RN-80: a Pós aberta para ouvir o motivo de número `indice` (de 0) desta nota do bruto. */
export function ouvirMotivoPath(projetoId: string, corteId: string, notaId: string, indice: number): string {
  return `${postProductionPath(projetoId, corteId)}&nota=${notaId}&motivo=${indice}`;
}

/** O motivo que o endereço pede para ouvir; `null` sem ele ou ilegível. */
export function motivoPedido(busca: URLSearchParams): { notaId: string; indice: number } | null {
  const notaId = busca.get('nota');
  const motivo = busca.get('motivo') ?? '';
  return notaId && /^\d+$/.test(motivo) ? { notaId, indice: Number(motivo) } : null;
}

export function resolveRenderCompletionPath(params: {
  projetoId: string;
  corteId?: string;
  finished: boolean;
}): string | null {
  if (!params.corteId || !params.finished) return null;
  return finalReviewPath(params.projetoId, params.corteId);
}

export function isCorteVideoPronto(
  corte: Pick<Corte, 'id' | 'is_pos_producao'>,
  status: StatusExportCorte | undefined,
): boolean {
  // is_pos_producao do próprio corte é canônico: o backend só seta = 1 quando
  // upload_ready/video.mp4 existe (e ainda atualiza heuristicamente em getCorte
  // pra cortes legados). O exportStatus só lista APROVADO/PROCESSADO,
  // então sozinho falha pra cortes em outros status que mesmo assim foram
  // renderizados/publicados.
  return Boolean(status?.video_pronto || corte.is_pos_producao === 1);
}

/**
 * D-1041: só o corte que nunca gerou nada vai ao editor, onde a primeira geração
 * nasce dos cortes feitos lá. Com rastro de geração anterior (render, cenas, ponteiro
 * do arquivo), o caminho segue sendo regerar na Pós, que preserva o que já foi feito.
 * Mandar esse corte ao editor faria um laço: o editor conta o render como bruto
 * pronto e devolveria à Pós. Lê o próprio corte: o export não lista corte devolvido
 * a proposto, e "não sei" não pode virar "nunca gerou".
 */
export function nuncaGerouBruto(
  corte: Pick<Corte, 'id' | 'is_pos_producao' | 'arquivo_clip_path' | 'cenas_remotion'>,
  status: StatusExportCorte | undefined,
  p: { brutoAusente: boolean; arquivosLimpos: boolean },
): boolean {
  return (
    p.brutoAusente &&
    !p.arquivosLimpos &&
    !isCorteVideoPronto(corte, status) &&
    !corte.arquivo_clip_path &&
    parseCenasPayload(corte.cenas_remotion).cenas.length === 0
  );
}

/**
 * D-1041: o principal da Pós sem bruto dizia "a limpeza apagou" até em corte que
 * nunca teve bruto. `arquivos_limpos` só distingue a limpeza completa: fora dela, o
 * texto não culpa a limpeza. Render é GPU: o Enter não dispara, como já era (D-746). *
 * D-1072 (RN-38): o render final só libera com o plano de cenas validado; o backend
 * recusa o mesmo pedido. Falta de bruto vem antes, porque sem ele nem validar adianta.
 */
export const MOTIVO_PLANO_NAO_VALIDADO = 'Renderizar libera quando o plano estiver validado';

export function montarPrimarioDaPos(p: {
  rodando: boolean;
  progresso: number;
  videoPronto: boolean;
  brutoAusente: boolean;
  arquivosLimpos: boolean;
  nuncaGerou: boolean;
  gerandoBruto: boolean;
  planoValidado: boolean;
  onRenderizar: () => void;
  onIrAoEditor: () => void;
  /**
   * D-1164 (DIRECAO §5): o primário da Pós é "Validar plano" enquanto o plano não foi
   * validado, para a tela sempre ter um passo que se pode dar (o render continua travado
   * até validar, decisão de 06/11). Sem este callback o primário é o de antes.
   */
  onValidar?: () => void;
  validando?: boolean;
}) {
  if (p.brutoAusente && p.gerandoBruto && !p.rodando) {
    return {
      texto: 'Gerando bruto…',
      icone: 'loader' as const,
      onClick: p.onRenderizar,
      desabilitado: true,
      semEnter: true,
    };
  }
  if (p.nuncaGerou && !p.rodando) {
    return {
      texto: 'Gerar bruto no editor',
      icone: 'scissors' as const,
      onClick: p.onIrAoEditor,
      semEnter: true,
    };
  }
  if (p.onValidar && !p.planoValidado && !p.rodando && !p.brutoAusente) {
    return {
      texto: p.validando ? 'Validando…' : 'Validar plano',
      icone: p.validando ? ('loader' as const) : ('circle-check' as const),
      onClick: p.onValidar,
      desabilitado: false,
      semEnter: true,
    };
  }
  return {
    texto: p.rodando
      ? `Renderizando ${p.progresso}%`
      : p.videoPronto
        ? 'Renderizar de novo'
        : 'Renderizar final',
    icone: p.rodando ? ('loader' as const) : ('clapperboard' as const),
    onClick: p.onRenderizar,
    desabilitado: p.rodando || p.brutoAusente || !p.planoValidado,
    motivo: p.brutoAusente
      ? p.arquivosLimpos
        ? 'Sem o vídeo bruto (a limpeza apagou): regere o bruto antes de renderizar.'
        : 'Sem o vídeo bruto: regere o bruto antes de renderizar.'
      : p.planoValidado || p.rodando
        ? undefined
        : MOTIVO_PLANO_NAO_VALIDADO,
    semEnter: true,
  };
}

export function pickPostProductionEntryCut(
  cortes: Corte[],
  statuses: StatusExportCorte[] | undefined,
): Corte | undefined {
  const statusMap = new Map((statuses ?? []).map((status) => [status.corte_id, status] as const));
  return (
    cortes.find((corte) => isCorteVideoPronto(corte, statusMap.get(corte.id))) ??
    cortes.find(
      (corte) => statusMap.get(corte.id)?.raw_pronto || Boolean(corte.arquivo_clip_path),
    ) ??
    cortes[0]
  );
}

export type VideoFontePos = 'final' | 'raw' | 'graded';

/**
 * Escolhe qual fonte o player da tela Pos exibe por PADRAO (D-368).
 *
 * Bruto-first: enquanto o `clip_raw` existe (`brutoDisponivel`), mostra o
 * BRUTO; so cai pro graded quando o bruto some — regra do usuario "se tem
 * bruto e bruto, se nao tem bruto pode ser o grade". `final` (upload_ready)
 * vence quando o corte ja foi renderizado.
 *
 * D-430: o bruto deixou de ser apagado no fim do render, entao este padrao
 * praticamente nunca mais cai em `graded` sozinho. Por isso a escolha virou
 * sobreponivel pelo usuario — ver `resolverVideoFonteEfetiva`.
 */
export function resolverVideoFonte(params: {
  videoPronto: boolean;
  brutoDisponivel: boolean;
}): VideoFontePos {
  if (params.videoPronto) return 'final';
  return params.brutoDisponivel ? 'raw' : 'graded';
}

/** Fontes que existem em disco, na ordem em que o seletor as apresenta. */
export function fontesDisponiveis(params: {
  brutoDisponivel: boolean;
  gradedDisponivel: boolean;
  videoPronto: boolean;
}): VideoFontePos[] {
  const fontes: VideoFontePos[] = [];
  if (params.brutoDisponivel) fontes.push('raw');
  if (params.gradedDisponivel) fontes.push('graded');
  if (params.videoPronto) fontes.push('final');
  return fontes;
}

/**
 * Concilia a escolha manual do usuario com o padrao automatico (D-430).
 *
 * A escolha so vale enquanto aquela fonte existir: trocar de corte com a
 * selecao presa, ou perder o graded, cai de volta no padrao em vez de apontar
 * o player para um arquivo que nao esta la.
 */
export function resolverVideoFonteEfetiva(params: {
  escolhida: VideoFontePos | null;
  disponiveis: VideoFontePos[];
  automatica: VideoFontePos;
}): VideoFontePos {
  if (params.escolhida && params.disponiveis.includes(params.escolhida)) {
    return params.escolhida;
  }
  return params.automatica;
}

export function isCenaRemotion(value: unknown): value is CenaRemotion {
  if (!value || typeof value !== 'object') return false;
  const cena = value as Partial<CenaRemotion>;
  return (
    typeof cena.tipo === 'string' && typeof cena.inicio === 'number' && typeof cena.fim === 'number'
  );
}

export function parseCenasPayload(raw: unknown): CenasRemotionPayload {
  if (Array.isArray(raw)) return { cenas: raw.filter(isCenaRemotion) };

  if (raw && typeof raw === 'object') {
    const payload = raw as Partial<CenasRemotionPayload>;
    return {
      formato: typeof payload.formato === 'string' ? payload.formato : undefined,
      paleta: payload.paleta && typeof payload.paleta === 'object' ? payload.paleta : undefined,
      cenas: Array.isArray(payload.cenas) ? payload.cenas.filter(isCenaRemotion) : [],
    };
  }

  return { cenas: [] };
}

export function progressFromPipelineArtifacts(fases?: {
  raw: boolean;
  grade: boolean;
  overlays: boolean;
  compose: boolean;
  encode: boolean;
}): number {
  if (!fases) return 1;
  if (fases.encode) return 100;
  if (fases.compose) return 72;
  if (fases.overlays) return 55;
  if (fases.grade) return 22;
  if (fases.raw) return 8;
  return 1;
}
