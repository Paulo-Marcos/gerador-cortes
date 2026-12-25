import type { MouseEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Icon } from './Icon';
import { TELAS, type Migalha, type TelaId } from './upgradeRoutes';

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

/**
 * Vindo da lista, a seta VOLTA de verdade: a lista reabre com o filtro e a busca, e o voltar do
 * navegador, depois, não devolve ao corte. Por outro caminho (link colado), é um link comum.
 */
export function SetaDeVoltar({ para, texto }: { para: string; texto: string }) {
  const navegar = useNavigate();
  const vindoDaLista = veioDaLista(useLocation().state);
  const aoClicar = (evento: MouseEvent) => {
    // Ctrl/⌘/Shift + clique abre outra aba: é do navegador.
    if (!vindoDaLista || evento.ctrlKey || evento.metaKey || evento.shiftKey) return;
    evento.preventDefault();
    navegar(-1);
  };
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
