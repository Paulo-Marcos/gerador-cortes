import { SEM_BACKEND } from '@/lib/mensagemErro';
import type { CorteDoMapa } from '@/components/ui/mapa-da-live';
import type { DiaDaRegua } from '@/components/ui/regua-de-dias';
import { sortProjetosPorPublicacao } from '@/features/projetos/bibliotecaFiltros';
import { limpaSemFire, limpezaDoProjeto } from '@/features/projetos/limpezaDoProjeto';
import { estadoDoProjeto, ROTULO_DO_SELO, TOM_DO_ESTADO } from '@/features/projetos/statusMaps';
import { estaProntoPraYoutube } from '@/features/projetos/useProjetos';
import { estaAprovado, lerEstadoNoMapa } from '@/lib/statusDoCorte';
import { thumbnailUrl } from '@/lib/utils';
import type { Corte, Projeto } from '@/types/models';

// ─────────────────────────────────────────────────────────────────
// D-1148 (E-069 H-15; DIRECAO §7.1 e §11) · As regras da Biblioteca, sem React.
//
// Tudo sai da listagem de projetos que a tela já carrega (§11: "as últimas 8 lives"
// e "contagens do estado da casa" não pedem endpoint novo). Aqui moram a
// saudação, a frase do estado da casa, as casas da régua e as duas colunas.
// ─────────────────────────────────────────────────────────────────

const primeiroNome = (nome: string) => nome.trim().split(/\s+/)[0];

/** "Boa noite, Paulo." — só o primeiro nome, no feixe. Sem nome, "Boa noite." (§11). */
export function saudacao(hora: number, nome: string): string {
  const periodo = hora >= 5 && hora < 12 ? 'Bom dia' : hora >= 12 && hora < 18 ? 'Boa tarde' : 'Boa noite';
  const primeiro = primeiroNome(nome);
  return primeiro ? `${periodo}, ${primeiro}.` : `${periodo}.`;
}

/** D-1271: as lives da sala. A limpa sem Fire pendente fica só na lista completa, até o
 *  operador mandar baixar o vídeo de novo. */
export function livesDaSala(projetos: Projeto[]): Projeto[] {
  return projetos.filter((p) => p.rebaixando_video || !limpaSemFire(p));
}

const EM_CURSO = new Set(['aguardando', 'baixando', 'transcrevendo', 'analise']);
const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

/** A segunda linha da saudação: o que a casa pede agora, com número (nunca decorativa). */
export function estadoDaCasa(todas: Projeto[]): string {
  if (todas.length === 0) return 'A sala está pronta. Falta a primeira live.';
  const projetos = livesDaSala(todas);
  const estados = projetos.map((p) => ({ p, e: estadoDoProjeto(p).key }));
  const esperamOk = estados
    .filter(({ e }) => e === 'analisado')
    .reduce((soma, { p }) => soma + p.total_cortes, 0);
  if (esperamOk > 0) return `${plural(esperamOk, 'corte espera', 'cortes esperam')} o seu ok.`;
  const prontas = estados.filter(({ e }) => e === 'pronto-publicar').length;
  if (prontas > 0) return `${plural(prontas, 'live está pronta', 'lives estão prontas')} para publicar.`;
  const emCurso = estados.filter(({ e }) => EM_CURSO.has(e)).length;
  if (emCurso > 0) return `${plural(emCurso, 'live está', 'lives estão')} a caminho.`;
  const pendentes = projetos.filter((p) => p.rebaixando_video || (!estaProntoPraYoutube(p) && !p.arquivos_limpos)).length;
  if (pendentes > 0) return `${plural(pendentes, 'live espera', 'lives esperam')} você.`;
  const comFire = projetos.filter((p) => p.fires_pendentes > 0).length;
  if (comFire > 0) return `${plural(comFire, 'live tem', 'lives têm')} Fire pendente.`;
  return todas.every(estaProntoPraYoutube) ? 'Tudo no ar.' : 'Nenhuma live espera você.';
}

/** `AAAA-MM-DD` da data da live (`20260701`, `20260701153000` ou ISO). Vazio se não lê. */
export function diaDaLive(dataLive: string): string {
  const v = (dataLive || '').trim();
  const compacta = /^(\d{4})(\d{2})(\d{2})/.exec(v);
  if (compacta) return `${compacta[1]}-${compacta[2]}-${compacta[3]}`;
  const iso = /^(\d{4}-\d{2}-\d{2})/.exec(v);
  return iso ? iso[1] : '';
}

const doisDigitos = (n: number) => String(n).padStart(2, '0');
const diaLocal = (d: Date) => `${d.getFullYear()}-${doisDigitos(d.getMonth() + 1)}-${doisDigitos(d.getDate())}`;

/** O dia local de um instante que o backend manda em UTC e sem fuso (`criado_em`). Vazio se não lê. */
function diaLocalDoUtc(instante: string): string {
  const d = new Date(`${instante}Z`);
  return Number.isNaN(d.getTime()) ? '' : diaLocal(d);
}

const DATA_DO_SOBRETITULO = new Intl.DateTimeFormat('pt-BR', { weekday: 'short', day: '2-digit', month: 'short' });

/** "sex, 20 de nov": o pt-BR abrevia com ponto ("sex.", "nov."), que o desenho não tem. */
export function dataDoSobretitulo(agora: Date): string {
  const parte = Object.fromEntries(DATA_DO_SOBRETITULO.formatToParts(agora).map((p) => [p.type, p.value.replace('.', '')]));
  return `${parte.weekday}, ${parte.day} de ${parte.month}`;
}

/** O cabeçalho da tela (§7.1): a data no sobretítulo, "Boa noite, Paulo." com o nome no
 *  feixe (sem nome, nenhuma palavra: §11) e o estado da casa na segunda linha. */
export function cabecalhoDaBiblioteca(agora: Date, nome: string, projetos: Projeto[] | undefined) {
  return {
    titulo: saudacao(agora.getHours(), nome),
    destaque: primeiroNome(nome) || null,
    sobretitulo: dataDoSobretitulo(agora),
    sub: projetos ? estadoDaCasa(projetos) : undefined,
  };
}

/** A data da casa. A live colada por link só ganha a data dela no download: até lá, é a de quando
 *  entrou no app (D-1271), senão a que acabou de chegar ficaria fora da sala. */
const diaDaCasa = (p: Projeto) => diaDaLive(p.data_live) || diaLocalDoUtc(p.criado_em);

/** A casa de uma live na régua: a data dela, a capa, o título e o ponto de estado. */
function casaDaLive(p: Projeto, hoje: string): DiaDaRegua {
  const data = diaDaCasa(p);
  const estado = estadoDoProjeto(p).key;
  return {
    data,
    hoje: data === hoje,
    lives: [
      {
        id: p.id,
        titulo: p.titulo_live || 'Sem título',
        href: `/projetos/${p.id}`,
        capa: thumbnailUrl(p.youtube_url, 'mq') ?? undefined,
        tom: TOM_DO_ESTADO[estado],
        estado: ROTULO_DO_SELO[estado],
      },
    ],
  };
}

/** A última baixada primeiro (D-1271); no empate, a data da live decide. */
function sortPorDownload(a: Projeto, b: Projeto): number {
  return (b.criado_em || '').localeCompare(a.criado_em || '') || sortProjetosPorPublicacao(a, b);
}

/**
 * "As últimas 8 lives" (D-1153): uma casa por live, as 8 baixadas por último (D-1271), da
 * baixada há mais tempo para a mais recente. Com menos lives, menos casas; live sem data
 * nenhuma fica fora, porque a casa é identificada pela data.
 */
export function diasDaRegua(projetos: Projeto[], hoje: Date, quantas = 8): DiaDaRegua[] {
  const hojeLocal = diaLocal(hoje);
  return projetos
    .filter(diaDaCasa)
    .sort(sortPorDownload)
    .slice(0, quantas)
    .reverse()
    .map((p) => casaDaLive(p, hojeLocal));
}

/** O título da régua diz quantas lives ela mostra. */
export function tituloDaRegua(quantas: number): string {
  if (quantas === 0) return 'As últimas lives';
  return quantas === 1 ? 'A última live' : `As últimas ${quantas} lives`;
}

/** Trabalho começado (um corte aprovado ou já no ar), que ainda falta publicar e tem a mídia. */
const comecadaEParada = (p: Projeto) =>
  p.total_aprovados + p.total_publicados > 0 && !estaProntoPraYoutube(p) && !p.arquivos_limpos;

/** As que pedem atenção agora: o vídeo voltando ao disco, ou o download que falhou. */
const pedeAtencao = (p: Projeto) =>
  p.rebaixando_video || (p.status === 'erro' && !estaProntoPraYoutube(p) && !p.arquivos_limpos);

/** "Esperando você" (D-1271), menos a do destaque: as que pedem atenção, todas, e depois as
 *  começadas que falta publicar, até o limite. */
export function esperandoVoce(projetos: Projeto[], destaqueId: string | undefined, limite = 4): Projeto[] {
  const lives = projetos.filter((p) => p.id !== destaqueId).sort(sortProjetosPorPublicacao);
  const comecadas = lives.filter((p) => comecadaEParada(p) && !pedeAtencao(p));
  return [...lives.filter(pedeAtencao), ...comecadas.slice(0, limite)];
}

/** "Com Fire pendente" (D-1271): as publicadas ou limpas com Fire esperando shorts, menos a do
 *  destaque e as que já estão em "Esperando você". Sem limite: o Fire é o motivo de estarem na sala. */
export function comFirePendente(projetos: Projeto[], destaqueId: string | undefined): Projeto[] {
  return projetos
    .filter((p) => p.id !== destaqueId && p.fires_pendentes > 0 && !comecadaEParada(p) && !pedeAtencao(p))
    .sort(sortProjetosPorPublicacao);
}

/** "Prontas para limpar" (D-1271): no ar inteiras, sem Fire, com a mídia ainda no disco. A do
 *  destaque não sai: o "Continue" não tem o Limpar. */
export function prontasParaLimpar(projetos: Projeto[], limite = 4): Projeto[] {
  return projetos
    .filter((p) => estaProntoPraYoutube(p) && limpezaDoProjeto(p)?.chave === 'pronto')
    .sort(sortProjetosPorPublicacao)
    .slice(0, limite);
}

/** Os cortes no mini-mapa do "Continue": aprovado aceso, rejeitado riscado (§3.3). */
export function cortesDoMapa(cortes: Corte[], projetoId: string): CorteDoMapa[] {
  return cortes.map((c) => ({
    id: c.id,
    numero: c.numero,
    nome: c.titulo_proposto || c.tema_central,
    inicioSeg: c.inicio_seg,
    fimSeg: c.fim_seg,
    estado: lerEstadoNoMapa(c),
    aceso: estaAprovado(c.status),
    href: `/projetos/${projetoId}/cortes/${c.id}`,
  }));
}

/** O motivo do erro em palavras do operador: a falha de rede chega como "Failed to fetch". */
export function motivoDoErro(erro: unknown): string {
  if (erro instanceof TypeError) return SEM_BACKEND;
  return erro instanceof Error && erro.message ? erro.message : 'A lista de lives não chegou.';
}
