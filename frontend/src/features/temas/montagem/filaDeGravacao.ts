// RN-66: a montagem salva sozinha. Um envio por vez, sempre do estado mais novo: dois
// pedidos juntos poderiam chegar trocados, e o antigo apagaria o que o novo gravou.

export type EstadoDaGravacao = { situacao: 'salvo' | 'salvando' } | { situacao: 'falhou'; erro: unknown };

interface Opcoes<T> {
  enviar: (valor: T) => Promise<unknown>;
  aoMudar: (estado: EstadoDaGravacao) => void;
  /** Quanto esperar depois da última mudança: a pergunta não vai letra por letra. */
  espera?: number;
}

export function criarFilaDeGravacao<T>({ enviar, aoMudar, espera = 600 }: Opcoes<T>) {
  let pendente: { valor: T } | null = null;
  let emCurso: Promise<void> | null = null;
  let relogio: ReturnType<typeof setTimeout> | undefined;

  const esvaziar = async () => {
    while (pendente) {
      const lote = pendente;
      pendente = null;
      try {
        await enviar(lote.valor);
      } catch (erro) {
        // O que não foi gravado continua à espera, a menos que já haja coisa mais nova.
        pendente ??= lote;
        aoMudar({ situacao: 'falhou', erro });
        throw erro;
      }
    }
    aoMudar({ situacao: 'salvo' });
  };

  /** Grava o que falta, agora; a promessa rejeita se não der. */
  const gravarJa = (): Promise<void> => {
    clearTimeout(relogio);
    emCurso ??= esvaziar().finally(() => {
      emCurso = null;
    });
    return emCurso;
  };

  return {
    agendar(valor: T) {
      pendente = { valor };
      aoMudar({ situacao: 'salvando' });
      clearTimeout(relogio);
      // A falha já chegou à tela pelo `aoMudar`.
      relogio = setTimeout(() => void gravarJa().catch(() => undefined), espera);
    },
    gravarJa,
  };
}
