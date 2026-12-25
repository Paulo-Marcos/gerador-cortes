import { formatarMb } from '@/features/editor/riscarCorte';
import type { PrevisaoDasPassagens } from '@/features/editor/api/temas';
import type { LimparArquivosResponse } from '@/features/projetos/api';
import type { Projeto } from '@/types/models';

// D-610: o que a live permite fazer com a mídia pesada, numa palavra.
//
// A regra é a do card antigo (D-457/D-598), trazida para cá para as duas
// Bibliotecas lerem o mesmo veredito:
//   · já limpa → nada a fazer (pode rebaixar o vídeo);
//   · baixando → nenhum selo: "pronto para limpar" ali convidaria a apagar o
//     vídeo que o pipeline ainda está gravando;
//   · com Fire pendente → a limpeza GUARDA bruto, shorts e vídeo desses cortes;
//   · sem Fire pendente → seguro limpar tudo.

export type LimpezaDoProjeto = {
  chave: 'limpo' | 'guardando' | 'pronto';
  texto: string;
  dica: string;
};

/** RN-15: a live limpa que já não guarda Fire. Nada mais a fazer nela (D-1271). */
export function limpaSemFire(projeto: Pick<Projeto, 'arquivos_limpos' | 'fires_pendentes'>): boolean {
  return projeto.arquivos_limpos && projeto.fires_pendentes === 0;
}

/** RN-15 (D-1271/D-1285): a live ainda pede algo do operador. A limpa sem Fire pendente não pede nada,
 *  até ele mandar baixar o vídeo de novo. */
export function aindaPedeAlgo(
  projeto: Pick<Projeto, 'arquivos_limpos' | 'fires_pendentes' | 'rebaixando_video'>,
): boolean {
  return projeto.rebaixando_video || !limpaSemFire(projeto);
}

export function limpezaDoProjeto(
  projeto: Pick<Projeto, 'arquivos_limpos' | 'fires_pendentes' | 'status'>,
): LimpezaDoProjeto | null {
  if (projeto.arquivos_limpos) {
    return {
      chave: 'limpo',
      texto: 'mídia limpa',
      dica: 'Vídeos e áudios já saíram do disco. Textos e metadados ficaram.',
    };
  }
  if (projeto.status === 'baixando') return null;

  const pendentes = projeto.fires_pendentes;
  if (pendentes > 0) {
    const plural = pendentes === 1 ? '' : 's';
    return {
      chave: 'guardando',
      texto: `${pendentes} fire pendente${plural}`,
      dica: `${pendentes} Fire${plural} ainda precisa${pendentes === 1 ? '' : 'm'} de shorts: limpar agora guarda o bruto, os shorts e o vídeo deles.`,
    };
  }
  return {
    chave: 'pronto',
    texto: 'pronto para limpar',
    dica: 'Nenhum Fire aguardando shorts. É seguro limpar a mídia pesada.',
  };
}

/** RN-15: o que o Limpar soltou e o que ele deixou ocupando o disco por causa dos temas. */
export function mensagemDaLimpeza(resultado: LimparArquivosResponse): string {
  const { liberado_mb, passagens_com_video: com = 0, passagens_sem_video: sem = 0, passagens_mb } = resultado;
  const frases = [`${formatarMb(liberado_mb)} liberados.`];
  if (com) {
    const ficou = com === 1 ? '1 passagem guardada ficou com o vídeo e ocupa' : `${com} passagens guardadas ficaram com o vídeo e ocupam`;
    frases.push(`${ficou} ${formatarMb(passagens_mb ?? 0)}.`);
  }
  if (sem) {
    const ficou = sem === 1 ? '1 passagem guardada ficou' : `${sem} passagens guardadas ficaram`;
    frases.push(`${ficou} só com a fala: não havia mais vídeo da live para copiar.`);
  }
  return frases.join(' ');
}

/** RN-15: o que "Remover projeto" diz antes de agir. Sem passagem guardada, só o aviso de sempre.
 *  `null` é a previsão que não veio: a cópia é feita do mesmo jeito, só não se sabe o tamanho. */
export function avisoAoRemover(previsao: PrevisaoDasPassagens | null): string {
  const frases = ['Esta ação não pode ser desfeita: o projeto e tudo o que ele carrega saem do app.'];
  if (!previsao) frases.push('O que você guardou para um tema fica com uma cópia do vídeo.');
  const { com_video: com, sem_video: sem, espaco_mb } = previsao ?? { com_video: 0, sem_video: 0, espaco_mb: 0 };
  if (com) {
    const ficam = com === 1 ? '1 passagem guardada para um tema fica' : `${com} passagens guardadas para temas ficam`;
    frases.push(`${ficam} com o vídeo: cerca de ${formatarMb(espaco_mb)} no disco.`);
  }
  if (sem) {
    const ficam = sem === 1 ? '1 passagem guardada fica' : `${sem} passagens guardadas ficam`;
    frases.push(`${ficam} só com a fala: o vídeo da live já não está no disco.`);
  }
  return frases.join(' ');
}
