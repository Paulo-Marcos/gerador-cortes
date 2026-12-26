import { estaAgendado, estaAprovado, estaNoAr } from '@/lib/statusDoCorte';
import type { ProgressoUpdate, StatusCorte, StatusExportCorte, StatusProjeto } from '@/types/models';
import { ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import type { ChromeBarra, ChromeEstado } from '@/upgrade/UpgradeChrome';

// ─────────────────────────────────────────────────────────────────
// D-870 · O rodapé do Workspace (Onda 3, nota 5).
//
// "O botão vermelho diz o próximo passo da live e fica sempre no canto
// inferior direito, como no editor." A tela respondia "o que fazer agora?"
// em vários lugares (um Publicar na faixa, o Aprovar em cada linha); o
// rodapé responde num só, com o verbo do passo. Decisões do Paulo:
//   analisar → Aprovar os N propostos (com confirmação) → renderizar →
//   publicar. "Gerar trechos" fica fora (não há sinal confiável de "já
//   feito", e pede a escolha Claude/Gemini). Não há render em lote: o
//   rodapé leva à Pós do próximo corte sem render.
// ─────────────────────────────────────────────────────────────────

export type ProximaAcao =
  | { tipo: 'carregando' }
  | { tipo: 'preparando'; montando?: boolean }
  | { tipo: 'analisando' }
  | { tipo: 'analisar' }
  /** RN-69: o vídeo montado que ficou sem corte. Não há live para analisar. */
  | { tipo: 'sem-corte' }
  | { tipo: 'erro' }
  | { tipo: 'aprovar'; quantos: number }
  | { tipo: 'renderizar'; corteId: string; numero: number }
  | { tipo: 'publicar'; total: number; liberado: boolean; motivo: string }
  | { tipo: 'encerrada' }
  | { tipo: 'no-ar' }
  /** Nada mais a enviar, mas há corte com a data no futuro. */
  | { tipo: 'agendado'; algumNoAr: boolean };

export type DadosDoRodape = {
  cortes: Array<{ id: string; numero: number; status: StatusCorte }>;
  statusList: StatusExportCorte[];
  prontidao: { total: number; liberado: boolean; detalhe: string };
  /** Live limpa é live encerrada (D-866): o vídeo apagado não se renderiza. */
  arquivosLimpos: boolean;
  /** Os dados da live ainda não chegaram (ou são da live anterior, no cache
   *  da rota): sem eles, "0 cortes" mente e o botão agiria na live errada. */
  carregando: boolean;
  /** A IA está analisando a live agora. */
  analisando: boolean;
  statusDoProjeto?: StatusProjeto;
  /** RN-69: nasceu de um roteiro, e não de uma live. */
  montado?: boolean;
};

/** Antes da transcrição pronta, a análise não tem o que ler. */
const PREPARANDO = new Set<StatusProjeto | undefined>(['pendente', 'baixando', 'transcrevendo']);

/**
 * A live retomada pela transcrição no computador segue em `erro` no banco até ela terminar
 * (RN-02, RN-49). Com a barra andando, dizer que falhou e oferecer o Reiniciar seria falso.
 */
export function statusComProgresso(
  status: StatusProjeto | undefined,
  progresso: Pick<ProgressoUpdate, 'status'> | null,
): StatusProjeto | undefined {
  const andando = progresso?.status === 'baixando' || progresso?.status === 'transcrevendo';
  return status === 'erro' && andando ? 'transcrevendo' : status;
}

export function proximaAcaoDaLive(d: DadosDoRodape): ProximaAcao {
  // Achado da pr-audit: só com "0 cortes" o rodapé oferecia "Analisar com a
  // IA ↵" ligado enquanto a live carregava (~230 ms), baixava, transcrevia
  // ou já estava sendo analisada — convite a pagar uma segunda análise.
  if (d.carregando) return { tipo: 'carregando' };
  if (d.analisando) return { tipo: 'analisando' };
  if (d.cortes.length === 0) {
    // A live que falhou se retoma pelo Reiniciar, que sabe a etapa em que ela parou.
    if (d.statusDoProjeto === 'erro') return { tipo: 'erro' };
    if (PREPARANDO.has(d.statusDoProjeto)) return d.montado ? { tipo: 'preparando', montando: true } : { tipo: 'preparando' };
    return { tipo: d.montado ? 'sem-corte' : 'analisar' };
  }

  const propostos = d.cortes.filter((c) => c.status === 'proposto').length;
  if (propostos > 0) return { tipo: 'aprovar', quantos: propostos };

  if (!d.arquivosLimpos) {
    const porId = new Map(d.statusList.map((s) => [s.corte_id, s]));
    const semRender = [...d.cortes]
      .sort((a, b) => a.numero - b.numero)
      .find((c) => {
        const s = porId.get(c.id);
        return estaAprovado(c.status) && !s?.video_pronto && !s?.youtube_url_publicado;
      });
    if (semRender) return { tipo: 'renderizar', corteId: semRender.id, numero: semRender.numero };
  }

  // Live limpa com pendência não tem como resolvê-la (o vídeo foi apagado):
  // está encerrada, e o rodapé diz isso sem alarme (decisão do Paulo).
  if (d.arquivosLimpos && d.prontidao.total > 0 && !d.prontidao.liberado)
    return { tipo: 'encerrada' };
  if (d.prontidao.total > 0)
    return {
      tipo: 'publicar',
      total: d.prontidao.total,
      liberado: d.prontidao.liberado,
      motivo: d.prontidao.detalhe,
    };
  if (d.statusList.some((s) => estaAgendado(s)))
    return { tipo: 'agendado', algumNoAr: d.statusList.some((s) => estaNoAr(s)) };
  return { tipo: 'no-ar' };
}

const cortes = (n: number) => `${n} ${n === 1 ? 'corte' : 'cortes'}`;

/** O passo vira o botão principal do rodapé — o mesmo lugar do editor. */
export function barraDoWorkspace(
  acao: ProximaAcao,
  h: {
    analisar: () => void;
    aprovarPropostos: (quantos: number) => void;
    renderizar: (corteId: string) => void;
    publicar: () => void;
  },
): ChromeBarra | undefined {
  switch (acao.tipo) {
    // Carregando: sem botão — qualquer verbo agora seria chute. Sem corte: o "Novo corte"
    // já está no topo da tela.
    case 'carregando':
    case 'sem-corte':
      return undefined;
    case 'preparando':
      return { primario: { texto: acao.montando ? 'Montando o vídeo…' : 'Preparando a live…', icone: 'loader', desabilitado: true } };
    case 'analisando':
      return { primario: { texto: 'Analisando a live…', icone: 'loader', desabilitado: true } };
    case 'analisar':
      return { primario: { texto: 'Analisar com a IA', icone: 'brain', onClick: h.analisar } };
    // A ação mora no quadro da falha, junto da mensagem: um "Reiniciar" só na tela.
    case 'erro':
      return {
        primario: {
          texto: 'Live com erro',
          icone: 'triangle-alert',
          desabilitado: true,
          motivo: 'Reinicie pelo quadro da falha, no alto da tela',
        },
      };
    case 'aprovar':
      return {
        primario: {
          texto: acao.quantos === 1 ? 'Aprovar o proposto' : `Aprovar os ${acao.quantos} propostos`,
          icone: 'check',
          onClick: () => h.aprovarPropostos(acao.quantos),
        },
      };
    case 'renderizar':
      return {
        primario: {
          texto: `Renderizar o #${acao.numero}`,
          icone: 'clapperboard',
          onClick: () => h.renderizar(acao.corteId),
        },
      };
    case 'publicar':
      return {
        primario: {
          texto: `Publicar ${cortes(acao.total)}`,
          icone: ICONE_DO_CONCEITO.publicar,
          onClick: h.publicar,
          desabilitado: !acao.liberado,
          motivo: acao.motivo,
        },
      };
    // Estados finais: apagados e SEM motivo — o motivo da barra sai em aviso
    // (amarelo, ícone de proibido), e a live fechada não é pendência.
    case 'encerrada':
      return { primario: { texto: 'Live encerrada', icone: 'circle-check', desabilitado: true } };
    case 'agendado':
      return {
        primario: {
          texto: acao.algumNoAr ? 'Tudo no ar ou agendado' : 'Tudo agendado',
          icone: 'circle-check',
          desabilitado: true,
        },
      };
    case 'no-ar':
      return { primario: { texto: 'Tudo no ar', icone: 'circle-check', desabilitado: true } };
  }
}

/** O pedido de confirmação do lote (decisão do Paulo: "com confirmação"). */
export function pedidoAprovarPropostos(quantos: number) {
  return {
    titulo: quantos === 1 ? 'Aprovar o proposto' : `Aprovar os ${quantos} propostos`,
    descricao:
      'Todos os cortes propostos da live — inclusive os que a busca ou o filtro escondem — ' +
      'viram aprovados e seguem para a pós-produção. Dá para devolver depois, corte a corte ' +
      'ou em lote.',
    confirmLabel: `Aprovar ${quantos}`,
  };
}

/**
 * O chip de estado da barra superior: o lote pronto ou o que falta. "Nada a
 * publicar" não é alarme — é a live fechada; pintar de amarelo fazia o
 * estado terminal parecer pendência. (Saiu do hook na D-870.)
 */
export function chipDaProntidao(p: { total: number; liberado: boolean; resumo: string }): ChromeEstado {
  if (p.total === 0)
    return { texto: 'nada a publicar', icone: 'circle-check', cor: 'var(--cc-fg-2)', bg: 'var(--cc-poco)' };
  if (p.liberado)
    return { texto: 'lote pronto', icone: 'circle-check', cor: 'var(--cc-ok)', bg: 'color-mix(in srgb, var(--cc-ok) 13%, transparent)' };
  return { texto: p.resumo, icone: 'triangle-alert', cor: 'var(--cc-aviso)', bg: 'color-mix(in srgb, var(--cc-aviso) 13%, transparent)' };
}
