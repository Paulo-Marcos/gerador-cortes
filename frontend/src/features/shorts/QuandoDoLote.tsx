// D-908: a seção "Quando" do lote — três respostas, e não um interruptor.
//
// "Agora" e "uma data para tudo" são o que o modal já tinha (D-580). A terceira,
// "distribuir pela janela do canal", é a que esta demanda traz: a agenda vem
// calculada ANTES do clique, linha a linha, e o operador mexe numa linha sem
// que as outras se refaçam. Burra: recebe tudo por prop, para o teste renderizar
// a lista em HTML e provar o que ela diz.
import type { ReactNode } from 'react';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import {
  chaveDaLinha,
  dataLegivel,
  ROTULO_DA_INTENSIDADE,
  resumoDaAgenda,
  type ModoDeQuando,
} from './agendaDoLote';
import { PASSO_EM_SEGUNDOS, type NotaDeAgendamento } from './agendamentoDoLote';
import { FrasesDaFila } from './FrasesDaFila';
import type { FilaDoDestino, LinhaDaAgenda } from './loteApi';
import { Caixa, rotuloCurto, Secao } from './pecasDoLote';

interface Props {
  modo: ModoDeQuando;
  onModo: (modo: ModoDeQuando) => void;
  /** A data única (modo `uma_data`). */
  agendarPara: string;
  onAgendarPara: (valor: string) => void;
  problemaDoAgendamento: string | null;
  notas: NotaDeAgendamento[];
  /** A agenda distribuída (modo `distribuir`). */
  linhas: LinhaDaAgenda[];
  /** RN-84: a fila de cada rede, contando estes itens. */
  filas?: FilaDoDestino[];
  carregandoAgenda: boolean;
  erroDaAgenda: string | null;
  problemasDasLinhas: Map<string, string>;
  onAjustarLinha: (chave: string, agendarPara: string) => void;
  onRecalcular: () => void;
  /** O título de cada alvo, para a linha falar de vídeos e não de uuids. */
  rotuloDoAlvo: (alvoId: string) => string;
  /** A capa de cada alvo, ao lado do título; sem ela, a linha é só texto. */
  capaDoAlvo?: (alvoId: string) => ReactNode;
  /** Os modos oferecidos; sem a lista, os três (D-934: o YouTube longo não tem "agora"). */
  modos?: ModoDeQuando[];
}

const MODOS: { id: ModoDeQuando; titulo: string; nota: string }[] = [
  { id: 'agora', titulo: 'Agora', nota: 'cada destino publica assim que ficar pronto' },
  { id: 'uma_data', titulo: 'Uma data para tudo', nota: 'todos os itens no mesmo instante' },
  {
    id: 'distribuir',
    titulo: 'Distribuir pela janela do canal',
    nota: 'espaça pelos blocos do canal, enche o dia e passa para o próximo',
  },
];

export function QuandoDoLote(props: Props) {
  const { modo, onModo, modos } = props;
  return (
    <Secao titulo="Quando">
      <div className="flex flex-wrap gap-2">
        {MODOS.filter((m) => !modos || modos.includes(m.id)).map((m) => (
          <Caixa
            key={m.id}
            marcada={modo === m.id}
            onClick={() => onModo(m.id)}
            titulo={m.titulo}
            nota={m.nota}
          />
        ))}
      </div>
      {modo === 'uma_data' && <DataUnica {...props} />}
      {modo === 'distribuir' && <AgendaDistribuida {...props} />}
    </Secao>
  );
}

function DataUnica({ agendarPara, onAgendarPara, problemaDoAgendamento, notas }: Props) {
  return (
    <div className="space-y-2 rounded-ladrilho bg-poco p-2.5">
      <Input name="agendar_para"
        type="datetime-local"
        value={agendarPara}
        /* `step` põe o seletor do navegador na mesma grade de 5 em 5 do TikTok.
           Não é validação — o backend recusa de todo jeito —, é não deixar o
           operador escolher 14:03 para depois ouvir que 14:03 não existe. */
        step={PASSO_EM_SEGUNDOS}
        onChange={(e) => onAgendarPara(e.target.value)}
        className="w-[220px]"
      />
      {problemaDoAgendamento && <Problema texto={problemaDoAgendamento} />}
      <Notas notas={notas} />
    </div>
  );
}

function Notas({ notas }: { notas: NotaDeAgendamento[] }) {
  return (
    <ul className="space-y-1">
      {notas.map((nota) => (
        <li key={nota.plataforma} className="flex gap-1.5 text-micro text-fg-3">
          <span
            className={nota.como === 'sozinho' ? 'text-iris' : 'text-fg-2'}
          >
            {nota.como === 'sozinho' ? '●' : '○'}
          </span>
          <span>
            <b className="font-medium text-fg">{nota.plataforma}</b> — {nota.texto}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Problema({ texto }: { texto: string }) {
  return (
    <p
      role="alert"
      className="flex items-start gap-1 text-micro text-aviso"
    >
      <Icon name="triangle-alert" className="mt-px shrink-0" />
      {texto}
    </p>
  );
}

function AgendaDistribuida({
  linhas,
  filas = [],
  carregandoAgenda,
  erroDaAgenda,
  problemasDasLinhas,
  onAjustarLinha,
  onRecalcular,
  rotuloDoAlvo,
  capaDoAlvo,
  notas,
}: Props) {
  const resumo = resumoDaAgenda(linhas);
  return (
    <div className="space-y-2 rounded-ladrilho bg-poco p-2.5">
      <div className="flex flex-wrap items-center gap-2 text-micro text-fg-3">
        {carregandoAgenda ? (
          <span className="inline-flex items-center gap-1">
            <Icon name="loader-2" className="animate-spin" /> calculando a agenda…
          </span>
        ) : linhas.length === 0 ? (
          <span>escolha os trechos e as redes: a agenda aparece aqui antes de você publicar</span>
        ) : (
          <span>
            {resumo.comData} com data
            {resumo.semData > 0 && <> · {resumo.semData} sem data</>}
          </span>
        )}
        <div className="flex-1" />
        <button
          type="button"
          onClick={onRecalcular}
          disabled={carregandoAgenda || linhas.length === 0}
          className="inline-flex items-center gap-1 text-micro text-iris disabled:opacity-40"
        >
          <Icon name="rotate-ccw" />
          recalcular
        </button>
      </div>
      <FrasesDaFila filas={filas} />
      {erroDaAgenda && <Problema texto={erroDaAgenda} />}
      {linhas.length > 0 && (
        <ul className="space-y-1" aria-label="Agenda do lote">
          {linhas.map((linha) => (
            <LinhaDoItem
              key={chaveDaLinha(linha)}
              linha={linha}
              rotulo={rotuloDoAlvo(linha.alvo_id)}
              capa={capaDoAlvo?.(linha.alvo_id)}
              problema={problemasDasLinhas.get(chaveDaLinha(linha)) ?? null}
              onAjustar={(valor) => onAjustarLinha(chaveDaLinha(linha), valor)}
            />
          ))}
        </ul>
      )}
      <Notas notas={notas} />
    </div>
  );
}

function LinhaDoItem({
  linha,
  rotulo,
  capa,
  problema,
  onAjustar,
}: {
  linha: LinhaDaAgenda;
  rotulo: string;
  capa?: ReactNode;
  problema: string | null;
  onAjustar: (valor: string) => void;
}) {
  return (
    <li
      className={cn(
        'grid items-center gap-x-2 gap-y-0.5 rounded-etiqueta bg-painel-solido px-2 py-1.5 sm:grid-cols-[1fr_auto_auto]',
        problema && 'ring-1 ring-aviso',
      )}
    >
      <span className="flex min-w-0 items-center gap-2">
        {capa}
        <span className="min-w-0 truncate text-pequeno" title={rotulo}>
          {rotulo}
          <span className="ml-1.5 text-micro text-fg-2">
            → {rotuloCurto(linha.plataforma)}
          </span>
        </span>
      </span>
      <Input name="agendar_para"
        type="datetime-local"
        step={PASSO_EM_SEGUNDOS}
        aria-label={`Data de ${rotulo} no ${rotuloCurto(linha.plataforma)}`}
        value={linha.agendar_para}
        onChange={(e) => onAjustar(e.target.value)}
        className="h-7 w-[200px] text-micro"
      />
      <span className="text-micro text-fg-3">
        {linha.agendar_para ? (
          <>
            {dataLegivel(linha.agendar_para)}
            {linha.intensidade && (
              <span
                className={cn(
                  'ml-1.5 rounded-etiqueta px-1.5 py-0.5',
                  linha.intensidade === 'forte'
                    ? 'bg-ok/13 text-ok'
                    : 'bg-poco',
                )}
              >
                {ROTULO_DA_INTENSIDADE[linha.intensidade] ?? linha.intensidade}
              </span>
            )}
          </>
        ) : (
          <span className="text-aviso">sem data: {linha.motivo}</span>
        )}
      </span>
      {problema && (
        <span className="text-micro text-aviso sm:col-span-3">
          {problema}
        </span>
      )}
    </li>
  );
}
