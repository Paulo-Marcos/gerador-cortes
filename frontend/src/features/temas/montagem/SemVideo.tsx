import { Icon } from '@/upgrade/Icon';

/** A passagem fica na lista, com o aviso: sumir calada esconderia o buraco no vídeo. */
export function SemVideo({ url }: { url: string }) {
  return (
    <p className="flex items-start gap-1.5 text-pequeno text-aviso">
      <Icon name="triangle-alert" size={14} className="mt-0.5 flex-none" />
      <span>
        O vídeo desta passagem não está mais no disco. Para usá-la, baixe a{' '}
        <a href={url} target="_blank" rel="noreferrer" className="underline underline-offset-2">
          live
        </a>{' '}
        de novo.
      </span>
    </p>
  );
}
