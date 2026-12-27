import { Icon } from '@/components/ui/icon';
import type { MetadadoCorte } from '@/types/models';
import { ModalActionButton } from './modalPecas';
import type { CapitulosDoCorte } from './useCapitulosDoCorte';

// RN-74: o app acerta o tempo dos capítulos. A lista antiga ou torta se conserta sozinha ao
// abrir o corte; o que ele não conseguir vira um botão, e não um aviso sem saída.

type Situacao = Partial<
  Pick<MetadadoCorte, 'avisos_dos_capitulos' | 'capitulos_a_consertar' | 'conserto_que_nao_deu'>
>;

/** O que dizer sobre os capítulos; vazio = nada a resolver. */
export function recadoDosCapitulos(meta: Situacao | undefined): string {
  const avisos = meta?.avisos_dos_capitulos ?? [];
  if (avisos.length > 0) return `O YouTube não vai mostrar os capítulos: ${avisos.join('; ')}.`;
  if (meta?.conserto_que_nao_deu) {
    return `Não deu para conferir o tempo dos capítulos: ${meta.conserto_que_nao_deu}.`;
  }
  return '';
}

export function BotaoDeRefazer({ capitulos }: { capitulos?: CapitulosDoCorte }) {
  if (!capitulos) return null;
  return (
    <ModalActionButton
      icon={capitulos.refazendo ? undefined : 'refresh-cw'}
      carregando={capitulos.refazendo}
      disabled={capitulos.consertando}
      onClick={() => capitulos.refazer()}
    >
      Refazer capítulos
    </ModalActionButton>
  );
}

/** À vista mesmo com o bloco fechado: o YouTube ignora a lista inteira sem dizer nada. */
export function RecadoDosCapitulos({
  meta,
  capitulos,
}: {
  meta: Situacao | undefined;
  capitulos?: CapitulosDoCorte;
}) {
  if (capitulos?.consertando) {
    return (
      <p role="status" className="flex items-center gap-1.5 px-3 pb-2.5 text-pequeno text-fg-2">
        <Icon name="loader-2" className="shrink-0 animate-spin motion-reduce:animate-none" />
        Acertando o tempo dos capítulos…
      </p>
    );
  }
  const recado = recadoDosCapitulos(meta);
  if (!recado) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 px-3 pb-2.5">
      <p role="status" className="flex min-w-0 flex-1 basis-64 items-start gap-1.5 text-pequeno text-aviso">
        <Icon name="triangle-alert" className="mt-0.5 shrink-0" />
        <span>{recado}</span>
      </p>
      <BotaoDeRefazer capitulos={capitulos} />
    </div>
  );
}
