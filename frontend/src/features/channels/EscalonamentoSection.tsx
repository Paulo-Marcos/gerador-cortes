// D-908: seção "Horários de publicação" na página de Canais. Container:
// orquestra o I/O (hooks em useEscalonamento) e delega à grade do público e ao
// formulário de cada destino. É daqui que o lote de shorts tira a janela do canal.
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { Fragment, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import { useToast } from '@/components/ui/toaster';
import { escalonamentoApi, type Escalonamento } from '@/features/channels/api/escalonamento';
import type { SugestaoDoDestino } from '@/features/channels/api/sugestoes';
import { mensagemErro } from '@/lib/mensagemErro';
import { Icon } from '@/upgrade/Icon';
import { BlocosDoDestinoForm } from './BlocosDoDestinoForm';
import { ReferenciaDoPublicoGrade } from './ReferenciaDoPublicoGrade';
import { RitmoDaFilaForm } from './RitmoDaFilaForm';
import {
  faixasDaGrade,
  gradeDasFaixas,
  gradesIguais,
  trocarCelula,
  type GradeDoPublico,
} from './escalonamentoPublico';
import {
  useEscalonamento,
  useResetarEscalonamento,
  useSalvarDestino,
  useSalvarPublico,
} from './useEscalonamento';

interface Props {
  /** RN-86: os horários sugeridos por rede; ausente enquanto carrega, ou se a busca falhou. */
  sugestoes?: SugestaoDoDestino[];
}

export function EscalonamentoSection({ sugestoes }: Props) {
  const { notify } = useToast();
  const query = useEscalonamento();
  const salvarPublico = useSalvarPublico();
  const salvarDestino = useSalvarDestino();
  const resetar = useResetarEscalonamento();
  const pending = salvarPublico.isPending || salvarDestino.isPending || resetar.isPending;
  const dados = query.data;

  const avisarErro = (erro: unknown, fallback: string) =>
    notify(mensagemErro(erro, fallback), { tone: 'error' });

  const aoResetar = (chave: string, rotulo: string) => {
    resetar.mutate(chave, {
      onSuccess: () => notify(`${rotulo}: de volta ao padrão.`, { tone: 'info' }),
      onError: (erro) => avisarErro(erro, 'Erro ao resetar.'),
    });
  };

  return (
    <section className="grid gap-4 rounded-campo border border-fio bg-painel-solido p-5">
      <ApresentacaoDosHorarios />

      {query.isLoading && (
        <p className="flex items-center gap-2 text-linha text-fg-2">
          <Icon name="loader-2" size={16} className="animate-spin" />
          Carregando…
        </p>
      )}

      {query.isError && (
        <EstadoDeErro
          className="p-5"
          titulo="Não consegui carregar os horários"
          motivo={mensagemErro(query.error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void query.refetch()}
        />
      )}

      {dados && (
        <>
          <ReferenciaDoPublico
            dados={dados}
            pending={pending}
            onSalvar={(faixas) =>
              salvarPublico.mutate(faixas, {
                onSuccess: () => notify('Referência do público gravada.', { tone: 'success' }),
                onError: (erro) => avisarErro(erro, 'Erro ao gravar a referência.'),
              })
            }
            onResetar={() => aoResetar('publico', 'Referência do público')}
          />

          <div className="grid gap-3">
            <h3 className="text-corpo font-bold text-fg">Blocos por rede</h3>
            <p className="text-xs text-fg-2">
              O TikTok tem duas filas na mesma conta, a dos shorts e a dos horizontais, cada uma com
              o seu ritmo. Horas iguais nas duas fazem dois posts saírem juntos.
            </p>
            {dados.destinos.map((destino) => (
              <Fragment key={destino.destino}>
                <BlocosDoDestinoForm
                  destino={destino}
                  sugestao={sugestoes?.find((s) => s.destino === destino.destino)}
                  diasDaSemana={dados.dias_da_semana}
                  pending={pending}
                  onSave={(parametros) =>
                    salvarDestino.mutate(
                      { destino: destino.destino, parametros },
                      {
                        onSuccess: () => notify(`${destino.rotulo}: blocos gravados.`, { tone: 'success' }),
                        onError: (erro) => avisarErro(erro, 'Erro ao gravar os blocos.'),
                      },
                    )
                  }
                  onReset={() => aoResetar(destino.destino, destino.rotulo)}
                  onSugerir={async () => (await escalonamentoApi.sugerirBlocos(destino.destino)).blocos}
                />
                {destino.fila && destino.fila_padrao && (
                  <RitmoDaFilaForm
                    destino={destino.destino}
                    rotulo={destino.rotulo}
                    fila={destino.fila}
                    padrao={destino.fila_padrao}
                  />
                )}
              </Fragment>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

function ApresentacaoDosHorarios() {
  return (
    <div>
      <h2 className="text-lg font-semibold text-fg">Horários de publicação</h2>
      <p className="mt-1 text-sm text-fg-2">
        Um lote de shorts lançado de uma vez disputa as mesmas impressões; o YouTube trata uma
        cadência inumana como sinal de conteúdo inautêntico. Com a janela do canal, o lote
        "distribuir pela janela" espaça cada item nos blocos abaixo, enche o dia e passa para o
        seguinte, partindo do último já agendado naquela rede. Com o controle da fila ligado,
        quando ela passa da meta o que entra ocupa os próximos dias, com mais vídeos por dia.
      </p>
    </div>
  );
}

/**
 * A grade do público com o rascunho local: o operador pinta, e só o "Salvar"
 * grava. A grade renasce do que o canal tem gravado sempre que ele muda.
 */
function ReferenciaDoPublico({
  dados,
  pending,
  onSalvar,
  onResetar,
}: {
  dados: Escalonamento;
  pending: boolean;
  onSalvar: (faixas: Escalonamento['faixas']) => void;
  onResetar: () => void;
}) {
  const gradeDoCanal = gradeDasFaixas(dados.faixas);
  const [grade, setGrade] = useState<GradeDoPublico>(gradeDoCanal);
  useEffect(() => {
    setGrade(gradeDasFaixas(dados.faixas));
  }, [dados.faixas]);
  const gradeMudou = !gradesIguais(grade, gradeDoCanal);
  // RN-86: quem concorda com o padrão também precisa poder gravá-lo: só a grade gravada
  // conta como a do canal na sugestão de horários.
  const podeSalvar = gradeMudou || !dados.publico_personalizado;
  useAlteracaoPendente(gradeMudou);

  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-corpo font-bold text-fg">Quando o público está lá</h3>
        {dados.publico_personalizado && (
          <span className="rounded-full border border-fio px-2 py-0.5 text-micro tracking-wide text-fg-3">
            personalizado
          </span>
        )}
      </div>
      <p className="text-xs text-fg-2">
        Copie do relatório "Quando seus espectadores estão no YouTube" (Studio → Público): pinte
        forte onde o mapa está escuro. Atualize de tempos em tempos; o padrão é a leitura de um
        canal de tarde/noite.
      </p>
      <ReferenciaDoPublicoGrade
        grade={grade}
        diasDaSemana={dados.dias_da_semana}
        onTrocar={(dia, hora) => setGrade((atual) => trocarCelula(atual, dia, hora))}
        desabilitado={pending}
      />
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onResetar}
          disabled={pending || !dados.publico_personalizado}
          className="inline-flex items-center gap-1 text-xs text-fg-2 hover:text-fg disabled:opacity-40"
        >
          <Icon name="rotate-ccw" />
          Voltar ao padrão
        </button>
        <Button variant="secundario"
          type="button"
          size="pq"
          disabled={pending || !podeSalvar}
          onClick={() => onSalvar(faixasDaGrade(grade))}
        >
          Salvar referência
        </Button>
      </div>
    </div>
  );
}
