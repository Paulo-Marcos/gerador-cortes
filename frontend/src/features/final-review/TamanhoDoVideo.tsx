import { useEffect, useState, type RefObject } from 'react';
import { Etiqueta } from '@/components/ui/etiqueta';

const ler = (video: HTMLVideoElement) =>
  video.videoWidth > 0 ? `${video.videoWidth}×${video.videoHeight}` : null;

/** A resolução que o navegador leu do arquivo aberto; antes de ele carregar, nada.
 *  Taxa de quadros e codec ficam de fora: o `<video>` não os informa. */
export function TamanhoDoVideo({
  videoRef,
  src,
}: {
  videoRef: RefObject<HTMLVideoElement | null>;
  src: string;
}) {
  const [tamanho, setTamanho] = useState<string | null>(null);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const atualizar = () => setTamanho(ler(video));
    atualizar();
    // `emptied`: o corte trocou, e a medida do anterior não vale para o próximo.
    video.addEventListener('loadedmetadata', atualizar);
    video.addEventListener('emptied', atualizar);
    return () => {
      video.removeEventListener('loadedmetadata', atualizar);
      video.removeEventListener('emptied', atualizar);
    };
  }, [videoRef, src]);

  return tamanho ? <Etiqueta className="num">{tamanho}</Etiqueta> : null;
}
