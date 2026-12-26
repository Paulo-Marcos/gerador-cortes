import { contarAgendados } from '@/features/projetos/contarAgendados';
import { emAnalise, esperaAnalise } from '@/features/projetos/statusMaps';
import { estaProntoPraYoutube } from '@/features/projetos/useProjetos';
import type { Projeto } from '@/types/models';

// ─────────────────────────────────────────────────────────────────
// D-1148 (E-069 H-15; DIRECAO §5 e §7.1) · O próximo passo de uma live, a ação do cartão
// da grade. É o primeiro buraco na ordem do fluxo (RN do ciclo da live: baixar →
// analisar → aprovar → renderizar → metadados → publicar), lido das contagens que a
// listagem já traz. Nenhuma busca a mais. (D-1282: o "Continue" da sala, que também o
// usava, saiu.)
// ─────────────────────────────────────────────────────────────────

export type ProximoPasso = { texto: string; to: string };

const cortes = (n: number) => `${n} ${n === 1 ? 'corte' : 'cortes'}`;

/** D-1289: o passo é uma decisão sua (revisar os cortes propostos ou publicar)? Só esse leva o destaque. */
export const passoEsperaVoce = (passo: ProximoPasso) => /^(Revisar|Publicar) \d/.test(passo.texto);

/** O próximo passo da live, no verbo do operador e com o destino na casca. */
export function proximoPasso(p: Projeto): ProximoPasso {
  const live = `/projetos/${p.id}`;
  if (p.status === 'erro') return { texto: 'Ver o que falhou', to: live };
  if (p.status === 'pendente' || p.status === 'baixando') {
    return { texto: p.video_montado ? 'Acompanhar a montagem' : 'Acompanhar o download', to: live };
  }
  if (p.status === 'transcrevendo') return { texto: 'Acompanhar a transcrição', to: live };
  // Só leva à tela da live, onde o botão de mesmo nome abre a análise: a IA não parte daqui.
  if (esperaAnalise(p)) return { texto: 'Analisar com a IA', to: live };
  if (emAnalise(p)) return { texto: 'Acompanhar a análise', to: live };

  // RN-15 (D-1271): na publicada ou limpa com Fire, o que resta é publicar o vídeo que o Fire
  // guardou e, depois, fazer os shorts. Renderizar não: a mídia da limpa já saiu.
  if (p.fires_pendentes > 0 && (estaProntoPraYoutube(p) || p.arquivos_limpos)) {
    const prontosParaSubir = p.total_video_pronto - p.total_publicados;
    if (prontosParaSubir > 0 && p.total_com_meta >= p.total_video_pronto) {
      return { texto: `Publicar ${cortes(prontosParaSubir)}`, to: `${live}/final-review` };
    }
    return { texto: `Fazer os shorts de ${p.fires_pendentes} ${p.fires_pendentes === 1 ? 'Fire' : 'Fires'}`, to: '/shorts' };
  }

  // Daqui para baixo a live está analisada: as contagens dizem onde ela parou.
  if (p.total_cortes === 0 && p.video_montado) return { texto: 'Abrir o vídeo', to: live };
  if (p.total_cortes === 0) return { texto: 'Analisar com a IA', to: live };
  // Toda no ar não pede mais nada: as contagens de render e metadados podem estar
  // atrás (mídia limpa, metadados escritos no YouTube) sem que falte trabalho.
  if (estaProntoPraYoutube(p)) return { texto: contarAgendados(p) > 0 ? 'Ver os cortes agendados' : 'Ver os cortes no ar', to: `${live}/cortes` };
  const aprovados = p.total_aprovados;
  if (aprovados === 0) return { texto: `Revisar ${cortes(p.total_cortes)}`, to: `${live}/cortes` };
  if (p.total_video_pronto < aprovados) {
    return { texto: `Renderizar ${cortes(aprovados - p.total_video_pronto)}`, to: `${live}/post-production` };
  }
  if (p.total_com_meta < aprovados) {
    return { texto: `Escrever os metadados de ${cortes(aprovados - p.total_com_meta)}`, to: `${live}/metadados` };
  }
  const faltam = aprovados - p.total_publicados;
  if (faltam > 0) return { texto: `Publicar ${cortes(faltam)}`, to: `${live}/final-review` };
  return { texto: 'Ver os cortes no ar', to: `${live}/cortes` };
}
