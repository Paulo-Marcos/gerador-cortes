import { geracaoIaApi } from '@/features/ia';
import type { MetadadoCorte } from '@/types/models';
import type { MetadadoPatch } from './api/metadados';

type Textos = Pick<MetadadoCorte, 'titulo_youtube' | 'descricao_youtube' | 'titulo_provisorio'>;

/**
 * D-1043: com título e sem descrição, a IA completa e o título fica. Só com os dois
 * preenchidos há o que regerar, e regerar reescreve tudo: só aí há o que desfazer (D-746).
 * RN-33: o nome provisório não é título, e completar já o troca.
 */
export function estaCompleto(meta: Partial<Textos> | undefined): boolean {
  return Boolean(meta?.titulo_youtube && !meta.titulo_provisorio && meta.descricao_youtube);
}

export function rotuloDaGeracao(meta: Partial<Textos> | undefined): string {
  if (meta?.titulo_provisorio) return 'Gerar metadados';
  return estaCompleto(meta) ? 'Regerar metadados' : 'Completar metadados';
}

export function pedirGeracao(
  corteId: string,
  meta: Partial<Textos> | undefined,
  provider?: 'claude' | 'gemini',
) {
  return estaCompleto(meta)
    ? geracaoIaApi.regerarMetadadosClaude(corteId, provider)
    : geracaoIaApi.gerarMetadadosClaude(corteId, provider);
}

/** O que o Regerar vai reescrever. O blur salva antes do clique, e o `meta` ainda não tem esse texto (D-1054). */
export function montarVersaoAnterior(meta: MetadadoCorte, naoSalvo: MetadadoPatch): MetadadoPatch {
  return {
    titulo_youtube: meta.titulo_youtube,
    texto_capa: meta.texto_capa,
    descricao_youtube: meta.descricao_youtube,
    tags_youtube: meta.tags_youtube,
    ...naoSalvo,
  };
}
