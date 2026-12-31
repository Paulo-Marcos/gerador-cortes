// RN-92: quanto a IA acerta nos motivos da nota do bruto, por IA e por tipo de motivo.
import { Fragment } from 'react';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { EstadoVazio } from '@/components/ui/estado-vazio';
import { SeloDeProvider } from '@/components/ui/selo-provider';
import { Skeleton } from '@/components/ui/skeleton';
import {
  Tabela,
  TabelaCabeca,
  TabelaCelula,
  TabelaCorpo,
  TabelaLinha,
  TabelaTitulo,
} from '@/components/ui/tabela';
import { mensagemErro } from '@/lib/mensagemErro';
import type { AcertoDaIa } from './api';
import { useAcertoPorIa } from './useAcertoPorIa';

const TITULO = 'Acerto da nota do bruto';

type Contagem = Pick<AcertoDaIa, 'casos' | 'acertos' | 'marcados' | 'porcentagem'>;

function Numeros({ casos, acertos, marcados, porcentagem }: Contagem) {
  return (
    <>
      <TabelaCelula numero aDireita>{acertos} de {casos}</TabelaCelula>
      <TabelaCelula numero={porcentagem != null} aDireita className={porcentagem == null ? 'text-fg-3' : undefined}>
        {porcentagem == null ? 'poucos casos' : `${porcentagem}%`}
      </TabelaCelula>
      <TabelaCelula numero aDireita className="text-fg-2">{marcados}</TabelaCelula>
      <TabelaCelula numero aDireita className="text-fg-2">{casos - marcados}</TabelaCelula>
    </>
  );
}

function TabelaDeAcerto({ ias }: { ias: AcertoDaIa[] }) {
  return (
    <div className="overflow-x-auto rounded-cartao border border-fio bg-vidro">
      <Tabela>
        <TabelaCabeca>
          <TabelaLinha>
            <TabelaTitulo>IA</TabelaTitulo>
            <TabelaTitulo>Motivo</TabelaTitulo>
            <TabelaTitulo aDireita>Acertou</TabelaTitulo>
            <TabelaTitulo aDireita>Acerto</TabelaTitulo>
            <TabelaTitulo aDireita>Marcados por você</TabelaTitulo>
            <TabelaTitulo aDireita>Deduzidos pelo app</TabelaTitulo>
          </TabelaLinha>
        </TabelaCabeca>
        <TabelaCorpo>
          {ias.map((ia) => (
            <Fragment key={ia.ia}>
              <TabelaLinha className="font-semibold">
                <TabelaCelula><SeloDeProvider provider={ia.ia} /></TabelaCelula>
                <TabelaCelula>Todos os motivos</TabelaCelula>
                <Numeros {...ia} />
              </TabelaLinha>
              {ia.tipos.map((tipo) => (
                <TabelaLinha key={tipo.tipo}>
                  <TabelaCelula />
                  <TabelaCelula>{tipo.rotulo}</TabelaCelula>
                  <Numeros {...tipo} />
                </TabelaLinha>
              ))}
            </Fragment>
          ))}
        </TabelaCorpo>
      </Tabela>
    </div>
  );
}

export function AcertoPorIaSecao() {
  const { data, isError, error, refetch } = useAcertoPorIa();
  return (
    <section aria-label={TITULO} className="grid gap-2.5">
      <h2 className="text-linha text-fg">{TITULO}</h2>
      <p className="max-w-[90ch] text-pequeno text-fg-3">
        Vale a sua marca em cada motivo. Sem ela, nos motivos de gravidade média ou grave que você abriu, o app
        deduz quando o corte é aprovado: você mexeu naquele ponto, a IA acertou; não mexeu, não acertou.
      </p>
      {data ? (
        data.ias.length > 0 ? (
          <TabelaDeAcerto ias={data.ias} />
        ) : (
          <EstadoVazio
            icone="star"
            titulo="Nenhum motivo com resposta ainda"
            descricao="Abra a nota de um corte e diga, em cada motivo, se a IA acertou."
          />
        )
      ) : isError ? (
        <EstadoDeErro
          className="p-6"
          titulo="Não consegui carregar o acerto da IA"
          motivo={mensagemErro(error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void refetch()}
        />
      ) : (
        <div role="status">
          <span className="sr-only">Carregando o acerto da IA…</span>
          <Skeleton className="h-[120px] w-full" />
        </div>
      )}
    </section>
  );
}
