import { SEM_BACKEND, mensagemErro } from '@/lib/mensagemErro';
import { contarAgendados } from '@/features/projetos/contarAgendados';
import { aindaPedeAlgo } from '@/features/projetos/limpezaDoProjeto';
import { passoEsperaVoce, proximoPasso } from '@/features/projetos/proximoPasso';
import { estadoDoProjeto } from '@/features/projetos/statusMaps';
import { estaProntoPraYoutube } from '@/features/projetos/useProjetos';
import type { Projeto } from '@/types/models';

// ─────────────────────────────────────────────────────────────────
// D-1148 (E-069 H-15; DIRECAO §7.1 e §11) · As regras da Biblioteca, sem React.
//
// Tudo sai da listagem de projetos que a tela já carrega (§11: as "contagens do estado
// da casa" não pedem endpoint novo). Aqui moram a saudação e a frase do estado da casa;
// as casas da régua e as colunas saíram com a sala (D-1282).
// ─────────────────────────────────────────────────────────────────

const primeiroNome = (nome: string) => nome.trim().split(/\s+/)[0];

/** "Boa noite, Paulo." — só o primeiro nome, aceso. Sem nome, "Boa noite." (§11). */
export function saudacao(hora: number, nome: string): string {
  const periodo = hora >= 5 && hora < 12 ? 'Bom dia' : hora >= 12 && hora < 18 ? 'Boa tarde' : 'Boa noite';
  const primeiro = primeiroNome(nome);
  return primeiro ? `${periodo}, ${primeiro}.` : `${periodo}.`;
}

const EM_CURSO = new Set(['aguardando', 'baixando', 'transcrevendo', 'analise']);
const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

const espera = (frase: string) => ({ frase, espera: true });
const semPressa = (frase: string) => ({ frase, espera: false });
/** A mesma pergunta que acende a ação do cartão: a casa e o cartão não se contradizem. */
const temDecisao = (projetos: Projeto[]) => projetos.some((p) => passoEsperaVoce(proximoPasso(p)));

/** D-1296: "2 lives estão a caminho." ou, com falha na casa, "1 live falhou, 2 estão a caminho.". */
function resumoDasLives(falhas: number, n: number, um: string, varios: string): string {
  const verbo = n === 1 ? um : varios;
  if (falhas === 0) return `${plural(n, 'live', 'lives')} ${verbo}.`;
  return `${plural(falhas, 'live falhou', 'lives falharam')}${n > 0 ? `, ${n} ${verbo}` : ''}.`;
}

/** O que a casa pede agora e se é uma decisão sua (D-1289: só o ok e a publicação acendem a frase). */
function leituraDaCasa(todas: Projeto[]): { frase: string; espera: boolean } {
  if (todas.length === 0) return semPressa('Tudo pronto. Falta a primeira live.');
  const projetos = todas.filter(aindaPedeAlgo);
  const estados = projetos.map((p) => ({ p, e: estadoDoProjeto(p).key }));
  const esperamOk = estados
    .filter(({ e }) => e === 'analisado')
    .reduce((soma, { p }) => soma + p.total_cortes, 0);
  if (esperamOk > 0) return espera(`${plural(esperamOk, 'corte espera', 'cortes esperam')} o seu ok.`);
  const prontas = estados.filter(({ e }) => e === 'pronto-publicar').length;
  if (prontas > 0) return espera(`${plural(prontas, 'live está pronta', 'lives estão prontas')} para publicar.`);
  const falhas = estados.filter(({ e }) => e === 'erro').length;
  const emCurso = estados.filter(({ e }) => EM_CURSO.has(e)).length;
  if (emCurso > 0) return semPressa(resumoDasLives(falhas, emCurso, 'está a caminho', 'estão a caminho'));
  const semFalha = projetos.filter((p) => p.status !== 'erro');
  const pendentes = semFalha.filter((p) => p.rebaixando_video || (!estaProntoPraYoutube(p) && !p.arquivos_limpos));
  if (pendentes.length > 0)
    return { frase: resumoDasLives(falhas, pendentes.length, 'espera você', 'esperam você'), espera: temDecisao(pendentes) };
  const comFire = semFalha.filter((p) => p.fires_pendentes > 0);
  if (comFire.length > 0)
    return { frase: resumoDasLives(falhas, comFire.length, 'tem Fire pendente', 'têm Fire pendente'), espera: temDecisao(comFire) };
  if (falhas > 0) return semPressa(resumoDasLives(falhas, 0, '', ''));
  if (!todas.every(estaProntoPraYoutube)) return semPressa('Nenhuma live espera você.');
  return semPressa(todas.some((p) => contarAgendados(p) > 0) ? 'Tudo no ar ou agendado.' : 'Tudo no ar.');
}

/** A segunda linha da saudação: o que a casa pede agora, com número (nunca decorativa). */
export const estadoDaCasa = (todas: Projeto[]): string => leituraDaCasa(todas).frase;

/** Essa frase conta o que espera por você? Sem a lista ainda, não. */
export const casaEsperaVoce = (todas: Projeto[] | undefined): boolean => Boolean(todas && leituraDaCasa(todas).espera);

const DATA_DO_SOBRETITULO = new Intl.DateTimeFormat('pt-BR', { weekday: 'short', day: '2-digit', month: 'short' });

/** "sex, 20 de nov": o pt-BR abrevia com ponto ("sex.", "nov."), que o desenho não tem. */
export function dataDoSobretitulo(agora: Date): string {
  const parte = Object.fromEntries(DATA_DO_SOBRETITULO.formatToParts(agora).map((p) => [p.type, p.value.replace('.', '')]));
  return `${parte.weekday}, ${parte.day} de ${parte.month}`;
}

/** O cabeçalho da tela (§7.1): a data no sobretítulo, "Boa noite, Paulo." com o nome
 *  aceso (sem nome, nenhuma palavra: §11) e o estado da casa na segunda linha. */
export function cabecalhoDaBiblioteca(agora: Date, nome: string, projetos: Projeto[] | undefined) {
  return {
    titulo: saudacao(agora.getHours(), nome),
    destaque: primeiroNome(nome) || null,
    sobretitulo: dataDoSobretitulo(agora),
    sub: projetos ? estadoDaCasa(projetos) : undefined,
  };
}

/** O motivo do erro em palavras do operador: a falha de rede chega como "Failed to fetch". */
export function motivoDoErro(erro: unknown): string {
  if (erro instanceof TypeError) return SEM_BACKEND;
  const alternativa = 'A lista de lives não chegou.';
  return mensagemErro(erro, alternativa) || alternativa;
}
