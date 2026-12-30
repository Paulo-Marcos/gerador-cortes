import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { PALCO_DO_ESCOPO_KEY } from '@/features/channels/palcoDoEscopo';
import { mensagemErro } from '@/lib/mensagemErro';
import { ErroDaApi } from '@/shared/api/problem';
import { useDeleteLayoutPreset } from '@/shared/palco/useLayoutPresets';
import { useRelerOPalco } from './relerOPalco';
import { shortsApi } from './shortsApi';

type QuemSegue = Awaited<ReturnType<typeof shortsApi.quemSegueOPalco>>;

const contar = (n: number, um: string, varios: string) => (n === 0 ? [] : [`${n} ${n === 1 ? um : varios}`]);

const alguemSegue = (quem: QuemSegue) => quem.cortes > 0 || quem.lives > 0 || quem.canal;

/** A pergunta antes de apagar: quem segue o preset passa a herdar, e isso não se vê daqui (RN-81). */
export function perguntaDeApagar(nome: string, quem: QuemSegue | null): string {
  const pergunta = `Apagar o preset de palco "${nome}"?`;
  if (!quem) return `${pergunta} Não consegui conferir quais cortes, lives ou canal o usam: os que usarem passam a herdar.`;
  const usam = [...contar(quem.cortes, 'corte', 'cortes'), ...contar(quem.lives, 'live', 'lives'), ...(quem.canal ? ['o canal'] : [])];
  if (!alguemSegue(quem)) return pergunta;
  const lista = usam.length > 1 ? `${usam.slice(0, -1).join(', ')} e ${usam.at(-1)}` : usam[0];
  const frases = [pergunta, `Quem o usa como palco padrão: ${lista}. Sem ele, passa a valer o do nível de cima.`];
  if (quem.cortes_com_ajustes > 0) {
    const n = quem.cortes_com_ajustes;
    frases.push(`${n} ${n === 1 ? 'corte tem' : 'cortes têm'} ajustes feitos à mão no palco, que saem junto.`);
  }
  return frases.join(' ');
}

interface Opcoes {
  /** Na lista, o que ninguém segue sai no clique, como sempre saiu; quem sabe se alguém segue é o servidor. */
  soPerguntaSeUsado?: boolean;
  /** O palco do corte aberto no modal, se houver. */
  aberto?: PalcoAberto;
}

/**
 * O rascunho do palco do corte nasce do que valia ao abrir. Apagado o preset que ele seguia, a
 * gravação automática poria o palco apagado de volta no corte: por isso ele grava o que falta
 * antes, e recomeça do que passou a valer depois.
 */
export interface PalcoAberto {
  gravarPendente?: () => Promise<unknown>;
  refazer?: () => void;
}

/** Apaga um preset de palco depois de dizer quem o segue. */
export function useApagarPalco({ soPerguntaSeUsado = false, aberto }: Opcoes = {}) {
  const qc = useQueryClient();
  const remover = useDeleteLayoutPreset(useRelerOPalco());
  const [conferindo, setConferindo] = useState(false);

  const apagarSeLivre = async (id: string) => {
    try {
      await remover.mutateAsync({ id, soSeLivre: true });
      return true;
    } catch (erro) {
      if (!(erro instanceof ErroDaApi) || erro.codigo !== 'palco_em_uso') throw erro;
      remover.reset();
      return false;
    }
  };
  const perguntarEApagar = async ({ id, nome }: Preset, aoApagar?: () => void) => {
    const quem = await shortsApi.quemSegueOPalco(id).catch(() => null);
    if (!confirm(perguntaDeApagar(nome, quem))) return;
    await remover.mutateAsync(id);
    aoApagar?.();
    // Quem seguia o preset perdeu o nome, o @ e o contorno dele. Zerar, e não só reler: até a
    // leitura nova chegar, ou se ela falhar, o palco apagado continuaria editável na tela.
    const relendo = qc.resetQueries({ queryKey: PALCO_DO_ESCOPO_KEY });
    aberto?.refazer?.();
    await relendo;
  };
  const apagar = async (preset: Preset, aoApagar?: () => void) => {
    setConferindo(true);
    try {
      await aberto?.gravarPendente?.();
      if (soPerguntaSeUsado && (await apagarSeLivre(preset.id))) aoApagar?.();
      else await perguntarEApagar(preset, aoApagar);
    } catch {
      // O erro de apagar fica em `erro`; o de gravar o palco, no modal que o grava.
    } finally {
      setConferindo(false);
    }
  };
  return {
    apagar,
    apagando: conferindo,
    erro: remover.error ? mensagemErro(remover.error, 'erro desconhecido') : undefined,
  };
}

interface Preset {
  id: string;
  nome: string;
}
