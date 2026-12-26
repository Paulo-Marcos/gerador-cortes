import type { ReactNode } from 'react';
import { Button } from '@/components/ui/button';
import { mensagemErro } from '@/lib/mensagemErro';
import { tempoDaLive } from '@/lib/posicaoNoMapa';
import { Icon } from '@/upgrade/Icon';
import { partesDoEditor } from '@/upgrade/modoFoco';
import { useModoFocoAtivo } from '@/upgrade/useModoFoco';
import type { MapaDeAssuntos } from '../api/assuntos';
import { ListaDeAssuntos } from './ListaDeAssuntos';
import { assuntoDoMomento } from './leituraDosAssuntos';
import { useAssuntosDaLive, useGerarAssuntos } from './useAssuntosDaLive';

interface AssuntosDaLiveProps {
  projetoId: string;
  /** Onde o player está, em segundos da live. */
  currentTime: number;
  onIrPara: (seg: number) => void;
}

/**
 * RN-75: de que se fala neste ponto da live, e o mapa inteiro num clique. Só leitura: serve
 * para ver se a separação da IA está coerente enquanto se assiste.
 */
export function AssuntosDaLive({ projetoId, currentTime, onIrPara }: AssuntosDaLiveProps) {
  const { data: mapa, error, refetch } = useAssuntosDaLive(projetoId);
  // D-1085: no foco sobram o player e a onda.
  if (!partesDoEditor(useModoFocoAtivo()).faixaDeTempos) return null;
  if (error && !mapa) {
    return (
      <Falha texto={`Não foi possível ler os assuntos: ${mensagemErro(error, 'o backend não respondeu.')}`}>
        <Button variant="fantasma" size="pq" onClick={() => void refetch()}>
          Tentar de novo
        </Button>
      </Falha>
    );
  }
  if (!mapa || mapa.situacao === 'indisponivel') return null;
  if (mapa.situacao !== 'pronto') return <SemMapaAinda projetoId={projetoId} mapa={mapa} />;

  const atual = assuntoDoMomento(mapa.assuntos, currentTime);
  return (
    <Faixa>
      <span className="flex-none text-fg-3">Assunto</span>
      <strong data-parte="assunto-do-momento" className="min-w-0 truncate font-semibold text-fg" title={atual?.titulo}>
        {atual?.titulo}
      </strong>
      {atual ? (
        <span className="flex-none font-mono tabular-nums text-fg-3">
          {tempoDaLive(atual.inicio_seg)} – {tempoDaLive(atual.fim_seg)}
        </span>
      ) : null}
      <ListaDeAssuntos assuntos={mapa.assuntos} atual={atual} onIrPara={onIrPara} />
    </Faixa>
  );
}

function SemMapaAinda({ projetoId, mapa }: { projetoId: string; mapa: MapaDeAssuntos }) {
  const gerar = useGerarAssuntos(projetoId);
  if (mapa.situacao === 'gerando' || mapa.situacao === 'na_fila') {
    const gerando = mapa.situacao === 'gerando';
    return (
      <Faixa>
        <Icon
          name={gerando ? 'loader' : 'clock'}
          className={gerando ? 'text-info animate-spin motion-reduce:animate-none' : 'text-fg-3'}
        />
        <span role="status" className="text-fg-2">
          {gerando ? 'Separando os assuntos da live…' : 'Os assuntos da live saem no fim da análise.'}
        </span>
      </Faixa>
    );
  }
  const falhou = mapa.situacao === 'falhou';
  const botao = (
    <Button variant="fantasma" size="pq" carregando={gerar.isPending} onClick={() => gerar.mutate()}>
      {falhou ? 'Tentar de novo' : 'Gerar assuntos'}
    </Button>
  );
  if (falhou) return <Falha texto={`Não foi possível separar os assuntos. ${mapa.motivo}`}>{botao}</Falha>;
  return (
    <Faixa>
      <span className="text-fg-3">Esta live ainda não tem o mapa de assuntos.</span>
      {botao}
    </Faixa>
  );
}

function Falha({ texto, children }: { texto: string; children: ReactNode }) {
  return (
    <Faixa>
      <Icon name="triangle-alert" className="flex-none text-erro" />
      <span className="min-w-0 truncate text-fg-2" title={texto}>
        {texto}
      </span>
      {children}
    </Faixa>
  );
}

function Faixa({ children }: { children: ReactNode }) {
  return (
    <div data-parte="assuntos-da-live" className="flex min-h-7 flex-shrink-0 items-center gap-2 pb-2 text-pequeno">
      {children}
    </div>
  );
}
