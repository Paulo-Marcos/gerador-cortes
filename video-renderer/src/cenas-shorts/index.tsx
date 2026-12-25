import React from "react";
import { Sequence, useVideoConfig } from "remotion";
import type { Caption } from "@remotion/captions";
import { GanchoAbertura } from "./GanchoAbertura";
import type { EstiloDaLegenda } from "./sombrasDaLegenda";
import { LegendaShort } from "./LegendaShort";
import type { GanchoShort, LugarDaLegenda } from "./schema";

export { GanchoAbertura, LegendaShort };
export * from "./schema";

// D-465: a camada vertical do short.
//
// Diretório próprio, e não `cenas-v2/`: aquele está sob o lock
// `remotion-v2-card-contracts` e guarda o contrato visual HOMOLOGADO do vídeo
// horizontal. Vertical não é o horizontal girado — corpo de texto, ancoragem e
// duração mudam —, então misturar os dois só criaria condicional em cada card.

export interface CamadaShortProps {
  captions: Caption[];
  /** D-565: o gancho da abertura, ou `null` quando este short nao tem. */
  gancho?: GanchoShort | null;
  /** D-563: hex da palavra corrente da legenda. "" = o acento do canal. */
  legendaCor?: string;
  /** D-563: familia da fonte da legenda. "" = a do canal. */
  legendaFonte?: string;
  /** D-605: onde a legenda senta, ja com a heranca resolvida pelo backend. */
  legendaLugar?: LugarDaLegenda;
  /** D-913: contorno (o de sempre) ou só sombra. */
  legendaEstilo?: EstiloDaLegenda;
}

/** A camada que vai por cima do vídeo do short: gancho + legenda queimada. */
export const CamadaShort: React.FC<CamadaShortProps> = ({
  captions,
  gancho = null,
  legendaCor = "",
  legendaFonte = "",
  legendaLugar,
  legendaEstilo = "contorno",
}) => {
  const { fps } = useVideoConfig();

  return (
    <>
      {/* D-565: o gancho SEMPRE do zero — nao e uma cena posicionada na
          timeline, e a abertura. Ele e a legenda coexistem: ele no terco
          superior, ela no rodape, cada um na sua safe zone. */}
      {gancho?.texto ? (
        <Sequence durationInFrames={Math.max(1, Math.round(gancho.ateSeg * fps))}>
          <GanchoAbertura
            texto={gancho.texto}
            ateSeg={gancho.ateSeg}
            cor={gancho.cor ?? ""}
            realce={gancho.realce ?? "veu"}
            fonte={gancho.fonte ?? ""}
            tamanho={gancho.tamanho ?? 1}
            x={gancho.x}
            y={gancho.y}
            largura={gancho.largura}
          />
        </Sequence>
      ) : null}

      <LegendaShort
        captions={captions}
        cor={legendaCor}
        fonte={legendaFonte}
        lugar={legendaLugar}
        estilo={legendaEstilo}
      />
    </>
  );
};
