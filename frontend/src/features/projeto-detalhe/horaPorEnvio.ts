// RN-84: cada envio avulso leva a própria hora.
//
// O modal tem UM campo de data para todas as linhas. Assim que uma sai com a hora dele, o
// campo passa para a próxima vaga. O servidor reserva a hora quando o robô começa; entre o
// clique e a reserva, quem lembra das horas já usadas é a tela.
import { loteApi } from '@/features/shorts/loteApi';

type Buscar = (plataforma: string, emVoo: string[]) => Promise<string>;
type MudarCampo = (mudar: (atual: string) => string) => void;

interface Opcoes {
  plataforma: string;
  mudarCampo: MudarCampo;
  /** O envio falhou, mas o vídeo pode ter saído: a hora continua ocupada. */
  segurouAHora: (erro: unknown) => boolean;
  buscar?: Buscar;
}

export const SEM_HORA_LIVRE =
  'Outro corte já está subindo com esta hora, e não achei a próxima vaga. Escolha outra data e envie de novo.';

/** A primeira vaga que nenhum envio em andamento já levou, ou vazio se não houver. */
export async function vagaLivreDe(plataforma: string, emVoo: string[]): Promise<string> {
  // Uma vaga a mais que os envios em andamento: ao menos uma delas está livre.
  const alvos = Array.from({ length: emVoo.length + 1 }, (_, n) => `corte:avulso-${n}`);
  const { itens } = await loteApi.preverAgenda(alvos, [plataforma]);
  return itens.map((linha) => linha.agendar_para).find((vaga) => vaga && !emVoo.includes(vaga)) ?? '';
}

/** Envolve o envio: entrega a hora dele e põe no campo a do próximo. */
export function criarHoraPorEnvio({ plataforma, mudarCampo, segurouAHora, buscar = vagaLivreDe }: Opcoes) {
  const emVoo: string[] = [];
  let procura: Promise<string> | null = null;

  return async function comHora<T>(pedida: string, enviar: (hora: string) => Promise<T>): Promise<T> {
    if (!pedida) return enviar('');

    // A hora do campo pode já ter saído com outro corte: dois cliques seguidos, a busca que
    // falhou, o modal reaberto antes de o servidor anotar. Este leva a próxima vaga.
    let hora = pedida;
    while (emVoo.includes(hora)) {
      hora = await (procura ?? buscar(plataforma, [...emVoo]).catch(() => ''));
      if (!hora) throw new Error(SEM_HORA_LIVRE);
    }

    emVoo.push(hora);
    let devolvida = false;
    let seguinte = '';
    const desta = buscar(plataforma, [...emVoo])
      .catch(() => '')
      .then((vaga) => {
        // Sem vaga, o campo fica como está: vazio, o próximo publicaria na hora.
        if (vaga && !devolvida) {
          seguinte = vaga;
          mudarCampo((atual) => (atual === hora || atual === pedida ? vaga : atual));
        }
        if (procura === desta) procura = null;
        return vaga;
      });
    procura = desta;

    try {
      return await enviar(hora);
    } catch (erro) {
      if (!segurouAHora(erro)) {
        devolvida = true;
        mudarCampo((atual) => (seguinte && atual === seguinte ? hora : atual));
      }
      throw erro;
    } finally {
      emVoo.splice(emVoo.indexOf(hora), 1);
    }
  };
}

export type ComHora = ReturnType<typeof criarHoraPorEnvio>;
