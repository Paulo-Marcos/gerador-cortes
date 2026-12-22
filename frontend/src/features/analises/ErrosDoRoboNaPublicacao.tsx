// RN-55: quanto o robô de publicação erra por semana, e por quê. Fica recolhido acima das
// abas: o resumo da semana se lê sem abrir, e a tabela é para quando ele chama a atenção.
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { Selo } from '@/components/ui/selo';
import {
  Tabela,
  TabelaCabeca,
  TabelaCelula,
  TabelaCorpo,
  TabelaLinha,
  TabelaTitulo,
} from '@/components/ui/tabela';
import { mensagemErro } from '@/lib/mensagemErro';
import type { ErroDoRobo, SemanaDeErros } from './api';
import { CATEGORIAS, categoriasNaTabela, contar, diaEMes, resumirSemana } from './errosDoRobo';
import { useErrosDoRobo } from './useErrosDoRobo';

const TITULO = 'Erros do robô de publicação';
const MOLDURA = 'flex-none rounded-cartao border border-fio bg-vidro px-5 py-3.5 text-corpo shadow-topo';

export function ErrosDoRoboNaPublicacao() {
  const { data, isError, error, refetch } = useErrosDoRobo();

  if (!data) {
    if (isError) {
      return (
        <EstadoDeErro
          className="flex-none p-6"
          titulo="Não consegui carregar os erros do robô"
          motivo={mensagemErro(error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void refetch()}
        />
      );
    }
    return (
      <p role="status" className={`${MOLDURA} text-fg-3`}>
        Buscando os erros do robô…
      </p>
    );
  }

  const { semanas, recentes } = data;
  if (recentes.length === 0) {
    return (
      <p className={`${MOLDURA} text-fg-2`}>
        <strong className="font-semibold text-fg">{TITULO}</strong> · Nenhum nas últimas {semanas.length}{' '}
        semanas, no TikTok e no Instagram.
      </p>
    );
  }

  return (
    <details className={MOLDURA}>
      <summary className="cursor-pointer rounded-etiqueta text-fg-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco">
        <strong className="font-semibold text-fg">{TITULO}</strong> · {resumirSemana(semanas[0])}
      </summary>
      <div className="mt-4 grid gap-5">
        <PorSemana semanas={semanas} />
        <Recentes erros={recentes} />
      </div>
    </details>
  );
}

function PorSemana({ semanas }: { semanas: SemanaDeErros[] }) {
  const categorias = categoriasNaTabela(semanas);
  return (
    <section aria-label="Erros por semana" className="grid gap-2">
      <p className="text-pequeno text-fg-3">
        TikTok e Instagram, de segunda a domingo. "Resolvidos sozinhos" são as vezes em que o navegador só
        abriu na segunda tentativa; ficam fora do total.
      </p>
      <div className="overflow-x-auto">
        <Tabela>
          <TabelaCabeca>
            <TabelaLinha>
              <TabelaTitulo>Semana</TabelaTitulo>
              {categorias.map((c) => (
                <TabelaTitulo key={c} aDireita title={CATEGORIAS[c].explicacao}>
                  {CATEGORIAS[c].nome}
                </TabelaTitulo>
              ))}
              <TabelaTitulo aDireita>Total</TabelaTitulo>
              <TabelaTitulo aDireita>Resolvidos sozinhos</TabelaTitulo>
            </TabelaLinha>
          </TabelaCabeca>
          <TabelaCorpo>
            {semanas.map((semana) => (
              <TabelaLinha key={semana.inicio}>
                <TabelaCelula numero className="whitespace-nowrap text-fg-2">
                  {diaEMes(semana.inicio)} a {diaEMes(semana.fim)}
                </TabelaCelula>
                {categorias.map((c) => (
                  <Contagem key={c} n={contar(semana, c)} />
                ))}
                <Contagem n={semana.total} forte />
                <Contagem n={semana.resolvidos_sozinhos} />
              </TabelaLinha>
            ))}
          </TabelaCorpo>
        </Tabela>
      </div>
    </section>
  );
}

/** O zero recua para as semanas com erro saltarem. */
function Contagem({ n, forte = false }: { n: number; forte?: boolean }) {
  const tom = n === 0 ? 'text-fg-3' : forte ? 'font-semibold text-fg' : 'text-fg';
  return (
    <TabelaCelula numero aDireita className={tom}>
      {n}
    </TabelaCelula>
  );
}

function Recentes({ erros }: { erros: ErroDoRobo[] }) {
  return (
    <section aria-label="Erros mais recentes" className="grid gap-2">
      <h3 className="text-linha text-fg">Mais recentes</h3>
      <div className="max-h-96 overflow-auto">
        <Tabela>
          <TabelaCabeca>
            <TabelaLinha>
              <TabelaTitulo>Quando</TabelaTitulo>
              <TabelaTitulo>Rede</TabelaTitulo>
              <TabelaTitulo>Categoria</TabelaTitulo>
              <TabelaTitulo className="w-full">Vídeo e mensagem original</TabelaTitulo>
            </TabelaLinha>
          </TabelaCabeca>
          <TabelaCorpo>
            {erros.map((erro, i) => (
              // Dois erros do mesmo vídeo podem cair no mesmo minuto: a posição desempata.
              <TabelaLinha key={`${erro.ocorrido_em}-${erro.alvo_id}-${i}`}>
                <TabelaCelula numero className="whitespace-nowrap text-fg-2">
                  {diaEMes(erro.ocorrido_em)} {erro.ocorrido_em.slice(11)}
                </TabelaCelula>
                <TabelaCelula className="whitespace-nowrap">{erro.plataforma_rotulo}</TabelaCelula>
                <TabelaCelula>
                  <SeloDoErro erro={erro} />
                </TabelaCelula>
                <TabelaCelula className="py-2">
                  <p className={erro.rotulo ? '' : 'text-fg-3'}>{erro.rotulo || 'Vídeo apagado do app'}</p>
                  <p className="text-pequeno text-fg-2 [overflow-wrap:anywhere]">
                    {erro.mensagem || 'Sem mensagem gravada.'}
                  </p>
                </TabelaCelula>
              </TabelaLinha>
            ))}
          </TabelaCorpo>
        </Tabela>
      </div>
    </section>
  );
}

function SeloDoErro({ erro }: { erro: ErroDoRobo }) {
  if (erro.resolvido_sozinho) {
    return (
      <Selo tom="ok" dica="O navegador não abriu na primeira tentativa, e abriu na segunda.">
        Resolvido sozinho
      </Selo>
    );
  }
  const { nome, explicacao } = CATEGORIAS[erro.categoria];
  return (
    <Selo tom="erro" dica={explicacao}>
      {nome}
    </Selo>
  );
}
