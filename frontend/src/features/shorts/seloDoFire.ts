// D-1168 (E-069 H-20; DIRECAO §5 e §7.6) · O ÚNICO selo da linha do Fire: de quem é a vez.
//
// A linha mostra um selo só; contagens, duração e redes são texto de metadado. A ordem
// das perguntas é a de "o que o operador precisa saber primeiro": já acabou? só falta
// declarar que acabou? falta o vídeo-base? já tem short pronto? alguém mexeu? a IA propôs e ninguém olhou? nada ainda?
import type { TomDoSelo } from '@/components/ui/selo';
import { estaFinalizado, temEdicao } from './filtrosDosFires';
import { sinaisDasRedes } from './sinaisDasRedes';
import type { FireComBruto } from './shortsApi';

export interface SeloDoFire {
  tom: TomDoSelo;
  rotulo: string;
  dica: string;
  /** O selo é clicável: o clique declara o corte finalizado (RN-17). */
  finaliza?: true;
}

/**
 * Tudo que foi aprovado já está nas três redes? `completa` (D-905) só olha os renderizados; o
 * aprovado que ainda espera o render também é trabalho aberto. O app não finaliza sozinho: a
 * RN-17 diz que é declaração do operador, e o selo só a deixa a um clique.
 */
export function aptoAFinalizar(fire: FireComBruto): boolean {
  if (estaFinalizado(fire) || fire.shorts.aprovado > 0) return false;
  return sinaisDasRedes(fire).every((rede) => rede.ativa);
}

export function seloDoFire(fire: FireComBruto): SeloDoFire {
  if (estaFinalizado(fire)) {
    return { tom: 'ok', rotulo: 'Finalizado', dica: 'Os shorts deste corte já estão no YouTube, TikTok e Instagram' };
  }
  // Antes do "Sem bruto": com tudo no ar, não há o que regerar.
  if (aptoAFinalizar(fire)) {
    return {
      tom: 'convite',
      rotulo: 'Apto a finalizar',
      dica: 'Todos os shorts aprovados já estão no YouTube, TikTok e Instagram: clique para finalizar e tirar da fila',
      finaliza: true,
    };
  }
  if (!fire.tem_bruto) {
    return { tom: 'convite', rotulo: 'Sem bruto', dica: 'O vídeo do bruto saiu do disco: precisa regerar' };
  }
  if (fire.shorts.renderizado > 0) {
    return { tom: 'convite', rotulo: 'Tem pronto', dica: 'Já existe pelo menos um short renderizado, pronto para subir' };
  }
  if (temEdicao(fire)) {
    return { tom: 'neutro', rotulo: 'Em curadoria', dica: 'Você já decidiu, marcou trecho, escreveu gancho ou mexeu no palco deste corte' };
  }
  if (fire.shorts.total > 0) {
    return { tom: 'inerte', rotulo: 'Não comecei', dica: 'A IA propôs candidatos e ninguém passou por eles ainda' };
  }
  return { tom: 'inerte', rotulo: 'Sem candidatos', dica: 'Ainda não há trecho proposto para este corte' };
}
