// RN-86: os horários de hoje ao lado dos sugeridos, com a origem à vista. Aceitar só
// preenche o formulário: quem grava é o Salvar da rede.
import { Button } from '@/components/ui/button';
import { Etiqueta } from '@/components/ui/etiqueta';
import {
  Tabela,
  TabelaCabeca,
  TabelaCelula,
  TabelaCorpo,
  TabelaLinha,
  TabelaTitulo,
} from '@/components/ui/tabela';
import type { ParametrosDoDestino } from './api/escalonamento';
import type { DesempenhoDoCanal, ResultadoDaFaixa, SugestaoDoDestino } from './api/sugestoes';
import {
  falarDaFilaGrande,
  falarDoCanal,
  falarDoResultado,
  falarDosQueFicaramFora,
  horariosDoDia,
  horasSemDado,
  mesmosHorarios,
  nomeDosDias,
  seloDaOrigem,
} from './sugestaoDeHorarios';

interface Props {
  rotulo: string;
  atual: ParametrosDoDestino;
  /** O que está nos campos agora, ainda sem salvar. */
  noFormulario: ParametrosDoDestino;
  sugestao: SugestaoDoDestino;
  diasDaSemana: string[];
  onUsar: (parametros: ParametrosDoDestino) => void;
}

export function SugestaoDeHorarios({
  rotulo,
  atual,
  noFormulario,
  sugestao,
  diasDaSemana,
  onUsar,
}: Props) {
  const jaUsa = mesmosHorarios(atual, sugestao.parametros);
  const preenchido = !jaUsa && mesmosHorarios(noFormulario, sugestao.parametros);
  const daFila = jaUsa ? null : falarDaFilaGrande(sugestao);
  return (
    <section
      aria-label={`Horários sugeridos para ${rotulo}`}
      className="grid gap-2 rounded-campo border border-fio bg-vidro p-3 text-pequeno"
    >
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
        <dt className="text-fg-3">Hoje</dt>
        <dd className="tabular-nums text-fg-2">{horariosDoDia(atual)}</dd>
        <dt className="text-fg-3">Sugerido</dt>
        <dd className="tabular-nums text-fg">{horariosDoDia(sugestao.parametros)}</dd>
      </dl>
      <div className="flex flex-wrap items-center gap-2">
        <Etiqueta className="h-auto min-h-5 whitespace-normal py-0.5">
          {seloDaOrigem(sugestao)}
        </Etiqueta>
        {jaUsa || preenchido ? (
          <span role="status" className="text-fg-2">
            {preenchido
              ? `Preenchido abaixo. Confira e clique em Salvar ${rotulo}.`
              : 'Você já usa estes horários.'}
          </span>
        ) : (
          <Button
            type="button"
            variant="secundario"
            size="pq"
            onClick={() => onUsar(sugestao.parametros)}
          >
            Usar estes horários
          </Button>
        )}
      </div>
      {daFila && <p className="text-fg-2">{daFila}</p>}
      {sugestao.origem === 'grade_padrao' && (
        <p className="text-fg-2">
          Confira "Quando o público está lá" e grave a do seu canal: a sugestão passa a seguir ela.
        </p>
      )}
      <PorQue sugestao={sugestao} diasDaSemana={diasDaSemana} />
    </section>
  );
}

function PorQue({ sugestao, diasDaSemana }: Pick<Props, 'sugestao' | 'diasDaSemana'>) {
  const { canal, estudo } = sugestao;
  return (
    <details>
      <summary className="w-fit cursor-pointer rounded-etiqueta text-fg-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco">
        Por quê?
      </summary>
      <div className="mt-2 grid gap-2 text-fg-2">
        <p>{falarDoCanal(canal)}</p>
        {canal && canal.videos > 0 && <LeituraDoCanal canal={canal} diasDaSemana={diasDaSemana} />}
        <p>
          <strong className="font-semibold text-fg">Estudos externos:</strong> {estudo.resumo}{' '}
          {estudo.frequencia} São médias do mundo inteiro.{' '}
          <a
            href={estudo.url}
            target="_blank"
            rel="noreferrer"
            className="text-iris underline underline-offset-2 hover:text-iris-2"
          >
            {estudo.fonte}
          </a>
          , lido em {estudo.lido_em.split('-').reverse().join('/')}.
        </p>
      </div>
    </details>
  );
}

function LeituraDoCanal({
  canal,
  diasDaSemana,
}: {
  canal: DesempenhoDoCanal;
  diasDaSemana: string[];
}) {
  const semDado = horasSemDado(canal);
  const fora = falarDosQueFicaramFora(canal);
  const horas = canal.horas
    .filter((h) => h.resultado.videos > 0)
    .map((h) => ({ nome: `${h.inicio}h–${h.fim}h`, resultado: h.resultado }));
  const dias = canal.dias.map((d) => ({
    nome: nomeDosDias(d.dias_da_semana, diasDaSemana),
    resultado: d.resultado,
  }));
  return (
    <>
      <Leitura titulo="Hora" linhas={horas} />
      {semDado && <p>Sem dado, porque você nunca publicou nelas: {semDado}.</p>}
      <Leitura titulo="Dia" linhas={dias} />
      <p>
        Views em {canal.dias_da_medida} dias sobre o normal do canal na época, comparadas com o
        conjunto dos seus vídeos. Entre parênteses, a margem de incerteza. Relação não é causa: tema
        e duração também pesam.
      </p>
      {fora && <p>{fora}</p>}
    </>
  );
}

function Leitura({
  titulo,
  linhas,
}: {
  titulo: string;
  linhas: { nome: string; resultado: ResultadoDaFaixa }[];
}) {
  return (
    <div className="overflow-x-auto">
      <Tabela>
        <TabelaCabeca>
          <TabelaLinha>
            <TabelaTitulo>{titulo}</TabelaTitulo>
            <TabelaTitulo aDireita>Vídeos</TabelaTitulo>
            <TabelaTitulo aDireita>Dias</TabelaTitulo>
            <TabelaTitulo>Frente ao conjunto</TabelaTitulo>
          </TabelaLinha>
        </TabelaCabeca>
        <TabelaCorpo>
          {linhas.map(({ nome, resultado }) => (
            <TabelaLinha key={nome}>
              <TabelaCelula className="whitespace-nowrap">{nome}</TabelaCelula>
              <TabelaCelula numero>{resultado.videos}</TabelaCelula>
              <TabelaCelula numero>{resultado.dias}</TabelaCelula>
              <TabelaCelula>{falarDoResultado(resultado)}</TabelaCelula>
            </TabelaLinha>
          ))}
        </TabelaCorpo>
      </Tabela>
    </div>
  );
}
