import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';
import type { YoutubeLayoutMode } from '@/shared/palco/youtubeLayout';
import { Icon } from '@/upgrade/Icon';
import { FERRAMENTA_ICONE, FERRAMENTA_TEXTO } from '../salaDoEditor';
import { LegendaDaOrigem } from './CenaComOrigem';

// O cabeçalho da linha do tempo da Pós (DIRECAO §7.4): título, contagens e as
// ferramentas. D-1274: na edição ele também recolhe e expande o corpo das pistas, e
// guarda a legenda das origens num popover (P2 do Paulo), em vez de uma linha entre as faixas.

export interface Recolher {
  recolhida: boolean;
  alternar: () => void;
  /** O id do corpo das pistas, para o `aria-controls`. */
  corpoId: string;
}

export interface ZoomDaLinha {
  podeAfastar: boolean;
  podeAproximar: boolean;
  afastar: () => void;
  aproximar: () => void;
}

interface Props {
  totalDeCenas: number;
  totalDeRegioes: number;
  cenasRenderizadas: boolean;
  palcoGerado: boolean;
  /** Na Pós com cenas, as cores são da origem no plano: o botão "Legenda" as explica. */
  comLegenda: boolean;
  readOnly: boolean;
  /** Sem ele (só leitura) a linha do tempo não recolhe. */
  recolher?: Recolher;
  zoom: ZoomDaLinha;
  onAddRegion?: (modo: YoutubeLayoutMode) => void;
  temRegiaoSelecionada: boolean;
  onAjustarInicioPinada?: () => void;
  onAjustarFimPinada?: () => void;
}

export function CabecalhoDaLinhaDoTempo(p: Props) {
  const recolhida = p.recolher?.recolhida ?? false;
  // Vão de 8 px: na coluna de 1280×720 (605 px úteis) tudo cabe numa linha. Mais estreita, o
  // grupo de ferramentas quebra inteiro e fica à direita, nunca um botão solto embaixo.
  return (
    <header className="flex flex-shrink-0 flex-wrap items-center gap-x-2 gap-y-1 border-b border-fio px-3 py-2">
      {p.recolher && <BotaoDeRecolher recolher={p.recolher} />}
      <h2 className="text-linha text-fg">Linha do tempo</h2>
      <span className={cn('inline-flex items-center gap-1 text-pequeno', p.cenasRenderizadas ? 'text-ok' : 'text-fg-2')}>
        {p.cenasRenderizadas && <Icon name="check" />}
        {p.totalDeCenas} cenas
      </span>
      <span className={cn('inline-flex items-center gap-1 text-pequeno', p.palcoGerado ? 'text-ok' : 'text-fg-2')}>
        {p.palcoGerado ? (
          <>
            <Icon name="check" />
            palco gerado
          </>
        ) : (
          `${p.totalDeRegioes} ${p.totalDeRegioes === 1 ? 'região' : 'regiões'}`
        )}
      </span>
      {p.comLegenda && <LegendaDaLinha />}
      {!p.readOnly && (
        <div data-testid="ferramentas-da-linha" className="ml-auto flex items-center gap-2">
          {p.onAddRegion && <AdicionarRegiao onAddRegion={p.onAddRegion} />}
          {p.temRegiaoSelecionada && (
            <AjustarRegiao onInicio={p.onAjustarInicioPinada} onFim={p.onAjustarFimPinada} />
          )}
          {/* Recolhida, não há pista para aproximar. */}
          {!recolhida && <BotoesDeZoom zoom={p.zoom} />}
        </div>
      )}
    </header>
  );
}

/** O popover do Radix dá o teclado: abre pelo Enter/Espaço, fecha no Esc e devolve o foco. */
export function LegendaDaLinha({ defaultOpen, portal }: { defaultOpen?: boolean; portal?: boolean }) {
  return (
    <Popover defaultOpen={defaultOpen}>
      <PopoverTrigger className={FERRAMENTA_TEXTO}>Legenda</PopoverTrigger>
      <PopoverContent align="start" portal={portal} aria-label="Legenda das origens" className="w-60 p-3">
        <LegendaDaOrigem className="flex-col" />
      </PopoverContent>
    </Popover>
  );
}

function BotaoDeRecolher({ recolher }: { recolher: Recolher }) {
  const rotulo = recolher.recolhida ? 'Mostrar a linha do tempo' : 'Recolher a linha do tempo';
  return (
    <Tooltip label={rotulo} side="bottom">
      <button
        type="button"
        onClick={recolher.alternar}
        aria-expanded={!recolher.recolhida}
        // Recolhida, o corpo sai da página: apontar para ele seria apontar para nada.
        aria-controls={recolher.recolhida ? undefined : recolher.corpoId}
        aria-label={rotulo}
        className={FERRAMENTA_ICONE}
      >
        <Icon name={recolher.recolhida ? 'chevron-right' : 'chevron-down'} />
      </button>
    </Tooltip>
  );
}

function AdicionarRegiao({ onAddRegion }: { onAddRegion: (modo: YoutubeLayoutMode) => void }) {
  return (
    <div className="flex items-center gap-1">
      <Tooltip label="Adicionar região Compartilhada no tempo atual" side="bottom">
        <button type="button" onClick={() => onAddRegion('compartilhada')} className={FERRAMENTA_TEXTO}>
          <Icon name="plus" />
          Comp.
        </button>
      </Tooltip>
      <Tooltip label="Adicionar região Full no tempo atual" side="bottom">
        <button type="button" onClick={() => onAddRegion('full')} className={FERRAMENTA_TEXTO}>
          <Icon name="plus" />
          Full
        </button>
      </Tooltip>
    </div>
  );
}

function AjustarRegiao({ onInicio, onFim }: { onInicio?: () => void; onFim?: () => void }) {
  return (
    <div className="flex items-center gap-1">
      <Tooltip label="[: ajusta o INÍCIO da região travada para o tempo atual" side="bottom">
        <button
          type="button"
          onClick={() => onInicio?.()}
          className={cn(FERRAMENTA_TEXTO, 'num')}
          aria-label="Ajustar início da região travada"
        >
          [
        </button>
      </Tooltip>
      <Tooltip label="]: ajusta o FIM da região travada para o tempo atual" side="bottom">
        <button
          type="button"
          onClick={() => onFim?.()}
          className={cn(FERRAMENTA_TEXTO, 'num')}
          aria-label="Ajustar fim da região travada"
        >
          ]
        </button>
      </Tooltip>
    </div>
  );
}

function BotoesDeZoom({ zoom }: { zoom: ZoomDaLinha }) {
  return (
    <>
      <Tooltip label="Diminuir zoom" side="bottom">
        <button
          type="button"
          onClick={zoom.afastar}
          disabled={!zoom.podeAfastar}
          aria-label="Diminuir zoom"
          className={FERRAMENTA_ICONE}
        >
          <Icon name="zoom-out" />
        </button>
      </Tooltip>
      <Tooltip label="Aumentar zoom (ou role o mouse sobre a timeline)" side="bottom">
        <button
          type="button"
          onClick={zoom.aproximar}
          disabled={!zoom.podeAproximar}
          aria-label="Aumentar zoom"
          className={FERRAMENTA_ICONE}
        >
          <Icon name="zoom-in" />
        </button>
      </Tooltip>
    </>
  );
}
