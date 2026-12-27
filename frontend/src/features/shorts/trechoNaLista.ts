import type { QueryClient, QueryKey } from '@tanstack/react-query';
import type { ShortSugerido, shortsApi } from './shortsApi';

// A gravação de um trecho aparece na tela no instante do gesto, sem esperar o servidor.
//
// Os ajustes e os recortes são mapas: mover um bloco manda o mapa inteiro, montado a partir do
// que a tela tem. Com a tela esperando o servidor, o segundo gesto partia do valor velho e
// apagava o primeiro; a legenda, solta, voltava ao lugar antigo até a resposta chegar; e o
// Ctrl+Z guardava o mesmo "antes" duas vezes.

type Lista = Awaited<ReturnType<typeof shortsApi.listarDoCorte>>;
type Campos = Record<string, unknown>;

const igual = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

function trocarNoTrecho(
  lista: Lista | undefined,
  shortId: string,
  trocar: (short: Campos) => Campos,
): Lista | undefined {
  if (!lista) return lista;
  return {
    ...lista,
    shorts: lista.shorts.map((short) =>
      short.id === shortId ? ({ ...short, ...trocar({ ...short }) } as ShortSugerido) : short,
    ),
  };
}

/** A lista com a mudança já aplicada. Campo que o trecho não tem não entra: não há o que devolver. */
function comAMudanca(lista: Lista | undefined, shortId: string, mudanca: Campos) {
  return trocarNoTrecho(lista, shortId, (short) =>
    Object.fromEntries(
      Object.entries(mudanca).filter(([campo, valor]) => campo in short && valor !== undefined),
    ),
  );
}

/** Desfaz a gravação que falhou, menos os campos que um gesto posterior já trocou de novo. */
function semAMudanca(
  lista: Lista | undefined,
  shortId: string,
  mudanca: Campos,
  antes: Campos,
) {
  return trocarNoTrecho(lista, shortId, (short) =>
    Object.fromEntries(
      Object.keys(mudanca)
        .filter((campo) => campo in antes && igual(short[campo], mudanca[campo]))
        .map((campo) => [campo, antes[campo]]),
    ),
  );
}

/** Mostra a mudança na lista já guardada e devolve como desfazê-la, para a gravação que falhar. */
export function mostrarNaLista(
  qc: QueryClient,
  chaveDaLista: QueryKey,
  shortId: string,
  mudanca: Campos,
): () => void {
  // Uma releitura em voo traria o trecho de antes deste gesto.
  void qc.cancelQueries({ queryKey: chaveDaLista });
  const antes = qc
    .getQueryData<Lista>(chaveDaLista)
    ?.shorts.find((short) => short.id === shortId);
  qc.setQueryData<Lista>(chaveDaLista, (atual) => comAMudanca(atual, shortId, mudanca));
  return () =>
    qc.setQueryData<Lista>(chaveDaLista, (atual) =>
      semAMudanca(atual, shortId, mudanca, { ...antes }),
    );
}
