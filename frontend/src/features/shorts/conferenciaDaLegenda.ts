// RN-56: o que a conferência da legenda diz ao operador, fora do componente.
//
// Toda frase fala da LEGENDA contra a VOZ. "Sincronia" sozinha não aparece: a tela já a
// usa para a voz contra a imagem, que é outro defeito e se corrige em outro lugar.
import type { TomDoSelo } from '@/upgrade/SeloDeEstado';
import type { Schema } from '@/shared/api';
import { comSegundos } from './capaDoShort';

export type ConferenciaDoShort = Schema<'ConferenciaDoShort'>;
export type Conferencias = Schema<'ConferenciasResponse'>;

export interface LeituraDaConferencia {
  tom: TomDoSelo;
  selo: string;
  explicacao: string;
  /** Só quando há algo a decidir. */
  oQueFazer?: string;
}

const NAO_CONFERIDA: LeituraDaConferencia = {
  tom: 'inerte',
  selo: 'legenda não conferida',
  explicacao: 'Ninguém comparou ainda o tempo da legenda com a voz deste vídeo.',
};

const POR_QUE_NAO_MEDIU: Record<string, string> = {
  sem_legenda: 'o short não tem legenda.',
  sem_referencia: 'não sobrou registro da legenda deste vídeo. Renderizar de novo cria um.',
  sem_arquivo: 'o vídeo não está mais no disco.',
  transcricao_desligada:
    'a transcrição neste computador está desligada. Ela liga com ASR_LOCAL_HABILITADO=true no backend/.env.',
  transcricao_nao_instalada:
    'a transcrição neste computador não está instalada (falta o faster-whisper no backend).',
  transcricao_falhou: 'a transcrição do áudio falhou. O motivo está no log do backend.',
  sem_fala: 'não ouvi fala no vídeo.',
};

const DO_YOUTUBE = 'A legenda deste vídeo veio do YouTube, que erra mais o tempo.';

export function lerConferencia(c: ConferenciaDoShort | undefined): LeituraDaConferencia {
  switch (c?.situacao) {
    case 'na_fila':
      return { tom: 'info', selo: 'legenda na fila', explicacao: 'Vai ser conferida em seguida, uma por vez.' };
    case 'conferindo':
      return { tom: 'info', selo: 'conferindo a legenda', explicacao: 'Ouvindo o vídeo para comparar com a legenda.' };
    case 'desatualizada':
      return {
        tom: 'inerte',
        selo: 'conferência antiga',
        explicacao: 'O vídeo foi renderizado de novo depois da última conferência da legenda.',
      };
    case 'sincronizada':
      return {
        tom: 'ok',
        selo: 'legenda no tempo da voz',
        explicacao: `Conferi ${c.palavras_casadas} das ${c.palavras_da_legenda} palavras.`,
      };
    case 'fora':
      return lerFora(c);
    case 'sem_medida':
      return lerSemMedida(c);
    default:
      return NAO_CONFERIDA;
  }
}

function lerFora(c: ConferenciaDoShort): LeituraDaConferencia {
  const segundos = `${(Math.abs(c.desvio_ms) / 1000).toFixed(1).replace('.', ',')} s`;
  const adiantada = c.desvio_ms > 0;
  const lado = adiantada ? 'antes' : 'depois';
  const inicio = comSegundos(c.comeca_em_seg);
  const explicacoes: Record<string, string> = {
    constante: `A legenda aparece ${segundos} ${lado} da voz, no vídeo inteiro.`,
    cresce: `A legenda sai do tempo a partir de ${inicio} e chega a ${segundos} ${lado} da voz.`,
    trecho: `A partir de ${inicio}, um trecho da legenda aparece ${segundos} ${lado} da voz.`,
  };
  return {
    tom: 'aviso',
    selo: `legenda ${adiantada ? 'adiantada' : 'atrasada'} ${segundos}`,
    explicacao: explicacoes[c.padrao] ?? explicacoes.trecho,
    oQueFazer: conselho(c, inicio),
  };
}

function conselho(c: ConferenciaDoShort, inicio: string): string {
  if (!c.renderizar_resolve) {
    return `Renderizar de novo não deve mudar isso. Assista a partir de ${inicio} antes de publicar.`;
  }
  return c.fonte_da_legenda
    ? `Renderizar de novo deve resolver. ${DO_YOUTUBE}`
    : 'Renderizar de novo deve resolver: este vídeo saiu antes da correção do tempo da legenda.';
}

function lerSemMedida(c: ConferenciaDoShort): LeituraDaConferencia {
  const motivo =
    c.motivo === 'poucas_palavras'
      ? `reconheci na voz ${c.palavras_casadas} das ${c.palavras_da_legenda} palavras da legenda (música por cima, ou texto diferente da fala).`
      : (POR_QUE_NAO_MEDIU[c.motivo] ?? 'motivo desconhecido.');
  return {
    tom: 'inerte',
    selo: 'legenda sem medida',
    explicacao: `Não deu para medir: ${motivo}`,
    oQueFazer: c.fonte_da_legenda === 'auto_legenda' ? `${DO_YOUTUBE} Assista antes de publicar.` : undefined,
  };
}

const ESPERANDO = new Set(['na_fila', 'conferindo']);

export function estaEsperando(c: ConferenciaDoShort | undefined): boolean {
  return ESPERANDO.has(c?.situacao ?? '');
}

/** Já tem um veredito, ou a explicação de não ter: pedir de novo é escolha, não falta. */
export function jaConferida(c: ConferenciaDoShort | undefined): boolean {
  return ['sincronizada', 'fora', 'sem_medida'].includes(c?.situacao ?? '');
}

/**
 * Dos shorts à vista, os que vale pedir: sem resultado para o vídeo de hoje, ou parados
 * porque a transcrição não rodou, que é o que muda quando o operador a liga.
 */
export function faltaConferir(conferencias: (ConferenciaDoShort | undefined)[]): number[] {
  return conferencias.flatMap((c, i) => {
    const semTranscricao = c?.motivo.startsWith('transcricao_') ?? false;
    return !estaEsperando(c) && (!jaConferida(c) || semTranscricao) ? [i] : [];
  });
}

/** O placar dos shorts à vista. "Sem medida" conta à parte: não é "no tempo". */
export function placarDaConferencia(conferencias: (ConferenciaDoShort | undefined)[]): string {
  const quantos = (situacao: string) => conferencias.filter((c) => c?.situacao === situacao).length;
  const partes = [
    [quantos('fora'), 'fora do tempo da voz'],
    [quantos('sincronizada'), 'no tempo da voz'],
    [quantos('sem_medida'), 'sem medida'],
  ] as const;
  const texto = partes.filter(([n]) => n > 0).map(([n, nome]) => `${n} ${nome}`).join(' · ');
  return texto ? `Legendas: ${texto}` : 'Compare o tempo da legenda com a voz antes de publicar.';
}
