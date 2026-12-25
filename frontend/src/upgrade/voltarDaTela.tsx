import { useEffect, useRef, type MouseEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Icon } from './Icon';
import { projetoDaRota, TELAS, telaDaRota, type Migalha, type TelaId } from './upgradeRoutes';

// A seta "voltar" da linha do topo. Ela seguia sempre a migalha de cima, e nas telas do Fire a
// migalha de cima é "Corte #N", a linha do corte na live: quem entrava pela lista de Shorts e
// voltava caía no corte, e não na lista. A trilha continua contando a origem (D-1051); a seta
// passa a sair para a tela de que esta é filha.

/** Para onde a seta leva quando não é a migalha de cima: as telas de um Fire voltam a Shorts. */
export function voltarDaTela(tela: TelaId): Migalha | undefined {
  if (TELAS[tela].dentroDe !== 'shorts') return undefined;
  return { texto: TELAS.shorts.titulo, to: TELAS.shorts.rota?.(null) };
}

/**
 * O `state` do link que sai da lista para uma tela-filha. Ele fica preso àquela entrada do
 * histórico do navegador, então diz com certeza que a entrada anterior é a lista.
 */
export const VINDO_DA_LISTA = { vindoDaLista: true } as const;

export function veioDaLista(estado: unknown): boolean {
  return Boolean((estado as Partial<typeof VINDO_DA_LISTA> | null)?.vindoDaLista);
}

// As etapas de um corte abrem de muitos lugares (a live, a Biblioteca, outra etapa, o ⌘K), e a
// migalha de cima não é a origem: no Editor, na Pós e em Metadados é a própria tela, e a seta
// não saía do lugar; na Revisão é sempre a live. Nelas quem diz a origem é o histórico do
// navegador, e não cada link que leva até lá.
const VOLTAM_A_ORIGEM: TelaId[] = ['cortes', 'pos', 'metadados', 'revisao'];

export function voltaAOrigem(tela: TelaId): boolean {
  return VOLTAM_A_ORIGEM.includes(tela) || (tela === 'projeto' && veioDeUmFire());
}

/**
 * A live volta à Biblioteca, menos para quem foi ver nela o corte de um Fire: ali a visita é um
 * desvio do trabalho no short, e a seta devolve a ele.
 */
function veioDeUmFire(): boolean {
  const { origem } = lerCaminho();
  return origem !== undefined && TELAS[telaDaRota(origem.pathname)].dentroDe === 'shorts';
}

/** O destino de quem abriu a tela pelo endereço: a live do corte. */
export function liveDaTela(trilha: Migalha[], pathname: string): { para: string; texto: string } {
  const para = TELAS.projeto.rota?.(projetoDaRota(pathname)) ?? '/projetos';
  return { para, texto: trilha.find((m) => m.to === para)?.texto ?? 'Live' };
}

/** Trocar de corte (J, K, a lista) empilha entradas, mas não é sair da tela. */
function mesmaTela(a: string, b: string): boolean {
  const tela = telaDaRota(a);
  if (tela === 'erro') return a === b;
  return tela === telaDaRota(b) && projetoDaRota(a) === projetoDaRota(b);
}

// O TypeScript 5.9 traz `NavigationHistoryEntry`, mas ainda não `window.navigation`.
declare global {
  interface Window {
    navigation?: { currentEntry: NavigationHistoryEntry | null; entries(): NavigationHistoryEntry[] };
  }
}

/**
 * Quantas entradas a pessoa andou dentro desta tela e a que estava aberta antes dela. O
 * navegador só lista as entradas do app nesta aba: daqui não se sai para outro site, e a
 * lista sobrevive ao recarregar.
 */
function lerCaminho(): { indice: number; dentro: number; origem?: URL } {
  const historico = typeof window === 'undefined' ? undefined : window.navigation;
  const atual = historico?.currentEntry;
  if (!historico || !atual?.url) return { indice: 0, dentro: 0 };
  const aqui = new URL(atual.url).pathname;
  const atras = historico.entries().slice(0, atual.index).reverse();
  const dentro = atras.findIndex((e) => !e.url || !mesmaTela(new URL(e.url).pathname, aqui));
  if (dentro < 0) return { indice: atual.index, dentro: atras.length };
  const url = atras[dentro].url;
  return { indice: atual.index, dentro, origem: url ? new URL(url) : undefined };
}

/**
 * Volta à tela de onde a pessoa veio, com o filtro e a aba que o endereço dela guarda. Sem
 * origem (endereço aberto direto), vai ao `padrao`. Nos dois casos a tela sai do caminho: o
 * voltar do navegador, depois, não devolve a ela.
 */
export function useVoltarAOrigem(padrao: { para: string; texto: string }) {
  const navegar = useNavigate();
  const { key } = useLocation();
  const troca = useRef<{ para: string; indice: number } | null>(null);
  useEffect(() => {
    if (!troca.current) return;
    const { para, indice } = troca.current;
    troca.current = null;
    // O ajuste por gravar pode barrar o recuo: ir depois a outro lugar não é a chegada dele.
    if (window.navigation?.currentEntry?.index === indice) void navegar(para, { replace: true });
  }, [key, navegar]);

  const { origem } = lerCaminho();
  const naOrigem = origem && {
    para: origem.pathname + origem.search,
    texto: origem.pathname === padrao.para ? padrao.texto : nomeDaTela(origem.pathname),
  };
  const voltar = () => {
    const { indice, dentro, origem: veioDe } = lerCaminho();
    if (veioDe) {
      void navegar(-(dentro + 1));
    } else if (dentro > 0) {
      // Recua à primeira entrada da tela e só então a troca: trocar daqui deixaria as outras atrás.
      troca.current = { para: padrao.para, indice: indice - dentro };
      void navegar(-dentro);
    } else {
      void navegar(padrao.para, { replace: true });
    }
  };
  return { ...(naOrigem ?? padrao), voltar };
}

function nomeDaTela(pathname: string): string {
  const { menu, titulo } = TELAS[telaDaRota(pathname)];
  return menu ?? titulo;
}

/** A seta das telas em que `voltaAOrigem`. */
export function SetaParaAOrigem({ padrao }: { padrao: { para: string; texto: string } }) {
  const { para, texto, voltar } = useVoltarAOrigem(padrao);
  const aoClicar = (evento: MouseEvent) => {
    if (abreEmOutraAba(evento)) return;
    evento.preventDefault();
    voltar();
  };
  return desenharSeta(para, texto, aoClicar);
}

/** Ctrl/⌘/Shift + clique abre outra aba: é do navegador. */
const abreEmOutraAba = (evento: MouseEvent) => evento.ctrlKey || evento.metaKey || evento.shiftKey;

/**
 * Vindo da lista, a seta VOLTA de verdade: a lista reabre com o filtro e a busca, e o voltar do
 * navegador, depois, não devolve ao corte. Por outro caminho (link colado), é um link comum.
 */
export function SetaDeVoltar({ para, texto }: { para: string; texto: string }) {
  const navegar = useNavigate();
  const vindoDaLista = veioDaLista(useLocation().state);
  const aoClicar = (evento: MouseEvent) => {
    if (!vindoDaLista || abreEmOutraAba(evento)) return;
    evento.preventDefault();
    navegar(-1);
  };
  return desenharSeta(para, texto, aoClicar);
}

function desenharSeta(para: string, texto: string, aoClicar: (evento: MouseEvent) => void) {
  return (
    <Link
      to={para}
      onClick={aoClicar}
      title={`Voltar para ${texto}`}
      aria-label={`Voltar para ${texto}`}
      className="inline-grid size-[38px] flex-none place-items-center rounded-pilula text-fg-2 hover:bg-vidro-2 hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco"
    >
      <Icon name="arrow-left" size={16} />
    </Link>
  );
}
