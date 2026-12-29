import { useEffect, useMemo, useRef, type ReactNode, type RefObject } from 'react';
import { brutoUrl, type PlanoDesenhavel, type ShortSugerido } from './shortsApi';
import { MascaraEnquadramento } from './MascaraEnquadramento';
import { PalcoPrevia } from './PalcoPrevia';
import { AvisoDoRosto } from './RostoNoTrecho';
import { SemPalcoAinda, SemJanelaMarcada } from './SemPalcoAinda';
import type { LeituraDoPlano } from './useTamanhoDoPalco';
import type { CSSProperties } from 'react';
import { ImagemDaParte } from '@/features/editor/fase1/ImagemDaParte';
import { pedacosDoShort } from './sincroniaDoShort';
import { SincroniaDoTrecho } from './SincroniaDoTrecho';
import { useSincroniaDoShort } from './useSincroniaDoShort';

interface Props {
  corteId: string;
  video: RefObject<HTMLVideoElement | null>;
  /** As do ARQUIVO, lidas nos metadados — mandam na proporção e na máscara. */
  dimensoes: { largura: number; altura: number };
  emQuadro: ShortSugerido | undefined;
  temPalco: boolean;
  palcoNaTela: boolean;
  planoNaTela: PlanoDesenhavel | null | undefined;
  /** Em que pé está a leitura do plano; ausente = o operador escolheu ver só o quadro cru. */
  leitura?: LeituraDoPlano & { data?: unknown };
  /** Abre o palco: o padrão do corte, com o id dele, ou o do trecho. */
  onMarcarJanela?: (presetDoCorte: string | null) => void;
  /** O gancho e a legenda, que trocam de pai conforme o palco entra ou sai. */
  legenda: ReactNode;
  onMetadados: (dados: { largura: number; altura: number; duracao: number }) => void;
  onTempo: (segundos: number) => void;
  aoBuscar: () => void;
}

/**
 * D-459/D-500: o bruto, e ao lado dele o short como vai sair.
 *
 * São duas telas com papéis diferentes: o quadro cru serve para escolher o
 * TRECHO, e a prévia do palco para julgar o ENQUADRAMENTO. Por isso convivem
 * em vez de uma substituir a outra.
 */
export function PlayerDoBruto({
  corteId,
  video,
  dimensoes,
  emQuadro,
  temPalco,
  palcoNaTela,
  planoNaTela,
  leitura,
  onMarcarJanela,
  legenda,
  onMetadados,
  onTempo,
  aoBuscar,
}: Props) {
  const lerMetadados = (el: HTMLVideoElement) =>
    onMetadados({ largura: el.videoWidth, altura: el.videoHeight, duracao: el.duration || 0 });

  // Com o bruto em cache, os metadados podem chegar antes de a tela montar, e o
  // evento se perde. Sem a resolução não há como marcar nem ajustar recorte.
  useEffect(() => {
    const el = video.current;
    if (dimensoes.largura === 0 && el && el.videoWidth > 0) lerMetadados(el);
  });

  const { segundo, previa, colagem } = usePreviaDaSincronia(emQuadro);

  return (
    <>
      <div className="flex min-h-0 w-full flex-[2] items-stretch justify-center gap-3">
        <div
          className="relative max-h-full w-full overflow-hidden rounded-ladrilho bg-black [aspect-ratio:var(--proporcao)]"
          style={{ '--proporcao': `${dimensoes.largura || 16} / ${dimensoes.altura || 9}` } as CSSProperties}
        >
          <video
            ref={video}
            src={brutoUrl(corteId)}
            controls
            onLoadedMetadata={(e) => lerMetadados(e.currentTarget)}
            onTimeUpdate={(e) => onTempo(e.currentTarget.currentTime)}
            // Mexer no cursor com a mão cancela a parada armada pelo
            // "Assistir" — senão um `pause` dispararia minutos depois, num
            // ponto que não tem nada a ver com o trecho que se mandou tocar.
            onSeeking={aoBuscar}
            className="absolute inset-0 h-full w-full"
          />
          <ImagemDaParte ligada videoRef={video} src={brutoUrl(corteId)} segundoRef={segundo} previa={previa} />
          {/* D-558: a máscara é o enquadramento DESENHADO, e some pelo
              mesmo motivo que o controle sumiu do modal — com palco, a
              janela 9:16 sobre o quadro cru não descreve o short que vai
              sair. Quem descreve é a prévia ao lado. Sem palco ela é a
              única prévia que existe, e continua. */}
          {emQuadro && !temPalco && (
            <MascaraEnquadramento
              largura={dimensoes.largura}
              altura={dimensoes.altura}
              focoX={emQuadro.foco_efetivo}
            >
              {legenda}
            </MascaraEnquadramento>
          )}
          {/* Com palco a legenda não perde o pai: ela vinha dentro da
              máscara e sairia de cena junto com ela. */}
          {emQuadro && temPalco && !palcoNaTela && legenda}

        </div>

        {palcoNaTela && planoNaTela && (
          <div className="flex min-h-0 flex-none flex-col items-center gap-1">
            <PalcoPrevia plano={planoNaTela} video={video} colagem={colagem}>
              {legenda}
            </PalcoPrevia>
            {/* D-562: aqui a prévia só MOSTRA. Mover e dimensionar as
                janelas passaram os dois para a seção 3 do "Definir o
                palco", onde a prévia é fixa e o controle de tamanho já
                morava — eram metades da mesma decisão em telas diferentes.
                O gesto era bom; o lugar é que estava errado. */}
            <span className="font-code text-micro text-fg-2">
              {leitura && !leitura.data ? 'montando o palco novo…' : 'como vai sair'}
            </span>
            <AvisoDoRosto plano={planoNaTela} />
          </div>
        )}
        {/* A prévia nunca some calada: no lugar dela fica o motivo. */}
        {emQuadro && leitura && !planoNaTela && (
          <div className="flex h-full flex-none flex-col items-center justify-center gap-2 rounded-ladrilho border border-fio-2 bg-poco p-3 text-center [aspect-ratio:9/16]">
            <SemPalcoAinda leitura={leitura} />
          </div>
        )}
        {emQuadro && leitura && planoNaTela && !temPalco && onMarcarJanela && (
          <SemJanelaMarcada corteId={corteId} onMarcar={onMarcarJanela} />
        )}
      </div>
      {emQuadro && <SincroniaDoTrecho key={emQuadro.id} corteId={corteId} shortId={emQuadro.id} />}
    </>
  );
}

/** RN-88: o segundo vídeo, que mostra a imagem já no lugar, no bruto e no palco. */
function usePreviaDaSincronia(emQuadro: ShortSugerido | undefined) {
  const segundo = useRef<HTMLVideoElement>(null);
  const { data } = useSincroniaDoShort(emQuadro?.id);
  return useMemo(() => {
    const pedacos = pedacosDoShort(data, emQuadro);
    const webcam = data?.caixa_da_webcam;
    return {
      segundo,
      previa: { pedacos, caixas: webcam && { webcam, tela: webcam } },
      colagem: { segundo, caixa: pedacos[0]?.alvo === 'webcam' ? webcam : undefined },
    };
  }, [data, emQuadro]);
}
