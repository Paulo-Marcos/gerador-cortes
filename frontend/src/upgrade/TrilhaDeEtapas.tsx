import { Link } from 'react-router-dom';
import { cn } from '@/lib/utils';
import { Icon } from './Icon';
import type { EtapaDaTrilha } from './trilhaDaLive';

// ─────────────────────────────────────────────────────────────────
// D-866 · A trilha da live, desenhada.
//
// Só nas telas de dentro de uma live (ou do Fire), sempre no mesmo lugar.
// Cada etapa leva o marcador (✓ ou o número), o nome e a contagem.
//
// D-1137 (E-069 H-13; DIRECAO §3.3 e §7.0): a trilha virou uma cápsula de vidro
// na linha do topo. Aceso × apagado: a etapa que falta tem só o contorno, a
// feita tem a bolinha `vidro-3` com o visto, e a atual é a etapa que está com você:
// a casa inteira no destaque, com o contorno dele (D-1289, §3.1).
// ─────────────────────────────────────────────────────────────────

const ETAPA = {
  agora: 'border-transparent bg-feixe text-sobre-feixe shadow-feixe',
  feita: 'border-transparent text-fg-2 hover:bg-vidro hover:text-fg',
  // D-1232: sobre o painel da cápsula com a capa atrás, `fg-3` não passa (§8.1). Quem
  // separa o que falta do que está feito é o marcador: só o contorno × o visto.
  todo: 'border-transparent text-fg-2 hover:bg-vidro hover:text-fg',
};

const BOLA = {
  agora: 'border-[1.5px] border-current',
  feita: 'bg-vidro-3 text-fg',
  todo: 'border-[1.5px] border-current',
};

function Marcador({ etapa, ordem }: { etapa: EtapaDaTrilha; ordem: number }) {
  const tom = etapa.agora ? 'agora' : etapa.feita ? 'feita' : 'todo';
  return (
    <span aria-hidden className={cn('inline-grid size-[18px] flex-none place-items-center rounded-full text-micro font-bold', BOLA[tom])}>
      {etapa.feita ? <Icon name="check" /> : ordem}
    </span>
  );
}

export function TrilhaDeEtapas({ etapas }: { etapas: EtapaDaTrilha[] }) {
  if (etapas.length === 0) return null;

  return (
    <nav
      aria-label={etapas[0].id === 'curar' ? 'Etapas do Fire' : 'Etapas da live'}
      className="cc-vidro-casca flex min-w-0 items-center gap-0.5 overflow-x-auto rounded-pilula p-1"
    >
      {etapas.map((e, i) => (
        <Link
          key={e.id}
          to={e.to}
          aria-current={e.agora ? 'step' : undefined}
          // O ✓ é desenho (aria-hidden): o leitor de tela ouve a palavra.
          aria-label={`${e.texto}: ${e.contagem}${e.feita ? ', concluída' : ''}`}
          title={e.doCorte ? `${e.texto} · este corte: ${e.doCorte} · na live: ${e.contagem}` : `${e.texto} · ${e.contagem}`}
          aria-description={e.doCorte ? `Este corte: ${e.doCorte}` : undefined}
          className={cn(
            'flex h-9 items-center gap-2 whitespace-nowrap rounded-pilula border pl-2.5 pr-3.5 text-pequeno font-semibold',
            'max-[1599px]:gap-1.5 max-[1599px]:pl-2 max-[1599px]:pr-2.5',
            // Sem espaço, quem cede é o texto da etapa atual (inteiro no title): as sete seguem à vista.
            e.agora ? 'min-w-32' : 'flex-none',
            'transition-colors duration-150 motion-reduce:transition-none',
            'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco',
            ETAPA[e.agora ? 'agora' : e.feita ? 'feita' : 'todo'],
          )}
        >
          <Marcador etapa={e} ordem={i + 1} />
          {e.texto}
          {/* Abaixo de 1600 px a contagem fica só na etapa atual; nas outras ela segue
              no rótulo acessível e no title, e a trilha cabe ao lado do seletor. */}
          <small className={cn('font-mono text-micro font-medium', e.agora ? 'min-w-0 truncate text-sobre-feixe' : 'text-fg-2 max-[1599px]:sr-only')}>{e.doCorte ?? e.contagem}</small>
        </Link>
      ))}
    </nav>
  );
}
