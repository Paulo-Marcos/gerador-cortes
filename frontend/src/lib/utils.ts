import { clsx, type ClassValue } from 'clsx';
import { extendTailwindMerge } from 'tailwind-merge';

// D-1122 (E-069 H-11b): a escala tipográfica da Sala escura (`text-micro` … `text-display`)
// é de TAMANHO. O tailwind-merge não a conhece e tratava `text-pequeno` como COR: ao lado de
// `text-fg` um dos dois era descartado em silêncio e o texto perdia o tamanho (ou a cor).
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      'font-size': [{ text: ['micro', 'pequeno', 'corpo', 'linha', 'secao', 'titulo', 'display'] }],
    },
  },
});

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function formatarDuracao(segundos: number): string {
  if (!segundos || segundos < 0) return '0:00';
  const h = Math.floor(segundos / 3600);
  const m = Math.floor((segundos % 3600) / 60);
  const s = Math.floor(segundos % 60);
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${m}:${String(s).padStart(2, '0')}`;
}

export function formatarDuracaoHMS(segundos: number): string {
  if (!segundos || segundos < 0) return '00:00:00';
  const h = Math.floor(segundos / 3600);
  const m = Math.floor((segundos % 3600) / 60);
  const s = Math.floor(segundos % 60);
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

const doisDigitos = (n: number) => String(n).padStart(2, '0');

/** D-1296: com hora, o dado é um instante em UTC e vai para o fuso do computador. Só com o dia,
 *  não há hora para converter. */
export function formatarDataLive(dataLive: string): string {
  if (!dataLive) return '';

  const compactMatch = dataLive.trim().match(/^(\d{4})(\d{2})(\d{2})(?:(\d{2})(\d{2})(\d{2}))?$/);
  if (compactMatch) {
    const [, ano, mes, dia, hora, minuto, segundo] = compactMatch;
    if (!hora) return `${dia}/${mes}/${ano}`;
    const local = new Date(Date.UTC(+ano, +mes - 1, +dia, +hora, +minuto, +segundo));
    const data = `${doisDigitos(local.getDate())}/${doisDigitos(local.getMonth() + 1)}/${local.getFullYear()}`;
    return `${data} ${doisDigitos(local.getHours())}:${doisDigitos(local.getMinutes())}`;
  }

  const parsed = new Date(dataLive);
  if (Number.isNaN(parsed.getTime())) return '';

  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(parsed);
}

export function extrairYoutubeId(url: string): string | null {
  if (!url) return null;
  const match = url.match(/(?:youtube\.com\/(?:watch\?v=|live\/)|youtu\.be\/)([\w-]{11})/);
  return match ? match[1] : null;
}

export function thumbnailUrl(
  youtubeUrl: string,
  quality: 'mq' | 'hq' | 'max' = 'mq',
): string | null {
  const id = extrairYoutubeId(youtubeUrl);
  if (!id) return null;
  const map = { mq: 'mqdefault', hq: 'hqdefault', max: 'maxresdefault' };
  return `https://i.ytimg.com/vi/${id}/${map[quality]}.jpg`;
}
