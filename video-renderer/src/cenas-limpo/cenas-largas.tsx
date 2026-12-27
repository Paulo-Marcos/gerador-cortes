import { useContext, type FC, type ReactNode } from "react";
import type { CenaRemotion } from "../schema";
import { Bloco, COLUNA, LarguraNaCaixaContext, GIZ_35, GIZ_55, Kicker, TIPO, Traco, linhasDoBloco } from "./Bloco";
import { CRESCIMENTO_MAXIMO, Enquadramento, estaNaZona } from "./Enquadramento";
import { useAcento, useEstiloDasCenas } from "./estilo-das-cenas";
import type { EstiloDasCenas } from "./estilo-das-cenas-schema";
import { VAO_ENTRE_MARCOS, desenhoDaLinhaDoTempo, type EspacoDoCard } from "./orientacao-da-linha-do-tempo";

// D-916: as cenas LARGAS, de quadro e de rodapé no estilo limpo (canvas
// "Catálogo B"). Na coluna do palco compartilhado elas encolhem para 440 —
// comparativo empilhado, linha do tempo em lista — porque a zona do corte é
// estreita; sobre o vídeo cheio usam a largura do catálogo, ou a da caixa do canal.

type Cena = { cena: CenaRemotion };

const Lado: FC<{ rotulo: string; texto?: string; corpo?: string; principal: boolean; largura: number }> = ({
  rotulo,
  texto,
  corpo,
  principal,
  largura,
}) => (
  <Bloco
    largura={largura}
    corDoTraco={principal ? undefined : GIZ_35}
    corDoKicker={principal ? undefined : GIZ_55}
    kicker={rotulo}
    titulo={texto}
    tituloStyle={{ fontSize: 36, fontWeight: 800, lineHeight: 1.05, letterSpacing: "-0.03em" }}
    corpo={corpo}
    gap={12}
  />
);

/**
 * D-965: o comparativo empilha onde o espaço é em pé — a coluna da
 * compartilhada e a caixa do cheio mais alta que larga. Lado a lado numa caixa
 * estreita, ele encolhia até a letra sumir.
 */
export function empilharComparativo(naZona: boolean, caixa: { w: number; h: number } | null): boolean {
  return naZona || (caixa !== null && caixa.h > caixa.w);
}

/** O "vs" entre os lados e o gap de 40 px de cada lado dele (D-1104). */
const LARGURA_DO_VS = 28;
const GAP_ENTRE_LADOS = 40;

/**
 * D-1104: lado a lado, a largura do contexto (caixa do cheio) é do comparativo
 * inteiro — cada lado leva a metade do que sobra do "vs" e dos gaps. Sem contexto,
 * ou empilhado (cada lado ocupa uma linha), vale a largura de sempre.
 */
export function larguraDoLado(contexto: number | null, empilhado: boolean): number | null {
  if (contexto === null || empilhado) return null;
  return Math.max(0, Math.floor((contexto - LARGURA_DO_VS - 2 * GAP_ENTRE_LADOS) / 2));
}

/** Comparativo: o lado A no acento, o lado B em giz a 35%, com "vs" entre eles. */
export const CenaComparativoLimpo: FC<Cena> = ({ cena }) => (
  <Enquadramento cena={cena}>
    <ComparativoDoCard cena={cena} />
  </Enquadramento>
);

// Filho do Enquadramento: só aqui o contexto da largura da caixa existe.
const ComparativoDoCard: FC<Cena> = ({ cena }) => {
  const empilhado = empilharComparativo(estaNaZona(cena), useEstiloDasCenas().zona_no_cheio);
  const doLado = larguraDoLado(useContext(LarguraNaCaixaContext), empilhado);
  const rotuloA = cena.rotuloA || cena.contexto || "Lado A";
  const rotuloB = cena.rotuloB || "Lado B";
  const vs = (
    <div
      style={{
        fontSize: 20,
        fontWeight: 800,
        color: GIZ_35,
        padding: empilhado ? "0 0 0 34px" : "60px 0 0",
        ...(doLado === null ? null : { width: LARGURA_DO_VS, flex: "0 0 auto", textAlign: "center" as const }),
      }}
    >
      vs
    </div>
  );
  // Cada lado é um Bloco que lê o contexto; aqui o contexto vira a metade.
  const lado = (filho: ReactNode) =>
    doLado === null ? filho : <LarguraNaCaixaContext.Provider value={doLado}>{filho}</LarguraNaCaixaContext.Provider>;
  return (
    <div style={{ display: "flex", flexDirection: empilhado ? "column" : "row", gap: empilhado ? 20 : GAP_ENTRE_LADOS, alignItems: "flex-start" }}>
      {lado(<Lado rotulo={rotuloA} texto={cena.texto} principal largura={empilhado ? COLUNA : 420} />)}
      {vs}
      {lado(<Lado rotulo={rotuloB} texto={cena.subtexto} principal={false} largura={empilhado ? COLUNA : 420} />)}
    </div>
  );
};

/** Lista: os números são o traço. */
export const CenaListaLimpo: FC<Cena> = ({ cena }) => {
  const acento = useAcento();
  return (
    <Enquadramento cena={cena}>
      <div style={{ display: "flex", flexDirection: "column", gap: 22, width: COLUNA }}>
        {linhasDoBloco([
          cena.texto ? <Kicker key="k">{cena.texto}</Kicker> : null,
          ...(cena.itens ?? []).slice(0, 5).map((item, i) => (
          <div key={`${i}-${item.titulo}`} style={{ display: "flex", gap: 22 }}>
            <div style={{ fontSize: 20, fontWeight: 800, color: acento, width: 36, paddingTop: 6, flex: "0 0 auto" }}>
              {String(i + 1).padStart(2, "0")}
            </div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 28, fontWeight: 700, lineHeight: 1.15, letterSpacing: "-0.02em" }}>{item.titulo}</div>
              {item.detalhe ? <div style={{ fontSize: 20, fontWeight: 500, color: "rgba(243,242,238,0.7)", marginTop: 4 }}>{item.detalhe}</div> : null}
            </div>
          </div>
          )),
        ])}
      </div>
    </Enquadramento>
  );
};

/** Linha do tempo: o traço vira trilho de 2 px com pontos no acento (o último em giz). */
export const CenaLinhaTempoLimpo: FC<Cena> = ({ cena }) => (
  <Enquadramento cena={cena}>
    <LinhaDoTempoDoCard cena={cena} />
  </Enquadramento>
);

/**
 * O retângulo em que o card senta: a zona da compartilhada, que no "preencher" o
 * deixa crescer e ignora a escala do canal, ou a caixa do vídeo cheio, onde ele só encolhe.
 */
function espacoDoCard(cena: CenaRemotion, estilo: EstiloDasCenas): EspacoDoCard | null {
  if (estaNaZona(cena) && cena.layout_card_zone) {
    return { ...cena.layout_card_zone, escala: 1, crescimento: estilo.ajuste === "preencher" ? CRESCIMENTO_MAXIMO : 1 };
  }
  return estilo.zona_no_cheio && { ...estilo.zona_no_cheio, escala: estilo.escala, crescimento: 1 };
}

// Filho do Enquadramento, como o comparativo: só aqui existe a largura da caixa.
const LinhaDoTempoDoCard: FC<Cena> = ({ cena }) => {
  const acento = useAcento();
  const marcos = (cena.marcos ?? []).slice(0, 5);
  const espaco = espacoDoCard(cena, useEstiloDasCenas());
  const { emPe, largura } = desenhoDaLinhaDoTempo(Math.max(1, marcos.length), espaco, useContext(LarguraNaCaixaContext));
  return (
    <div style={{ width: largura, display: "flex", flexDirection: "column", gap: 24 }}>
      {cena.texto ? <Kicker>{cena.texto}</Kicker> : null}
      <div style={{ position: "relative", paddingTop: emPe ? 0 : 24, paddingLeft: emPe ? 24 : 0 }}>
        <div style={{ position: "absolute", background: "rgba(243,242,238,0.25)", ...(emPe ? { left: 5, top: 0, bottom: 0, width: 2 } : { left: 0, right: 0, top: 10, height: 2 }) }} />
        <div style={{ display: "grid", gap: VAO_ENTRE_MARCOS, gridTemplateColumns: `repeat(${emPe ? 1 : Math.max(1, marcos.length)}, minmax(0, 1fr))` }}>
          {marcos.map((marco, i) => {
            const ultimo = i === marcos.length - 1 && marcos.length > 2;
            return (
              <div key={`${i}-${marco.data}`} style={{ position: "relative", overflowWrap: "break-word", color: ultimo ? GIZ_55 : undefined }}>
                <div style={{ position: "absolute", width: 12, height: 12, borderRadius: "50%", background: ultimo ? GIZ_35 : acento, ...(emPe ? { left: -24, top: 10 } : { left: 0, top: -20 }) }} />
                <div style={{ fontSize: 26, fontWeight: 800, letterSpacing: "-0.02em" }}>{marco.data}</div>
                <div style={{ fontSize: 20, fontWeight: 700, lineHeight: 1.2, marginTop: 4 }}>{marco.titulo}</div>
                {marco.detalhe ? <div style={{ fontSize: 16, color: GIZ_55, marginTop: 4 }}>{marco.detalhe}</div> : null}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

/** Fonte: um rodapé pequeno, traço de 4 px. */
export const CenaFonteLimpo: FC<Cena> = ({ cena }) => {
  const acento = useAcento();
  return (
    <Enquadramento cena={cena}>
      <div style={{ display: "flex", gap: 16, alignItems: "center", width: 360 }}>
        <Traco espessura={4} />
        <div>
          {linhasDoBloco([
            <div key="f">
              <div style={{ fontSize: 16, fontWeight: 800, letterSpacing: 3, color: acento }}>FONTE</div>
              <div style={{ fontSize: 20, fontWeight: 500, color: "rgba(243,242,238,0.7)" }}>{cena.fonte ?? cena.texto}</div>
              {cena.subtexto ? <div style={{ ...TIPO.rodape, fontSize: 16, color: GIZ_55 }}>{cena.subtexto}</div> : null}
            </div>,
          ])}
        </div>
      </div>
    </Enquadramento>
  );
};

/** Barra inferior: nome e papel de quem fala, no rodapé, com o papel no acento. */
export const CenaBarraInferiorLimpo: FC<Cena> = ({ cena }) => {
  const acento = useAcento();
  return (
    <Enquadramento cena={cena}>
      <div style={{ display: "flex", gap: 20, width: COLUNA }}>
        <Traco espessura={4} />
        <div>
          {linhasDoBloco([
            <div key="n" style={{ fontSize: 30, fontWeight: 800, letterSpacing: "-0.01em" }}>
              {cena.texto}
            </div>,
            cena.subtexto ? (
              <div key="p" style={{ fontSize: 20, fontWeight: 600, color: acento }}>
                {cena.subtexto}
              </div>
            ) : null,
          ])}
        </div>
      </div>
    </Enquadramento>
  );
};

/**
 * Chamada final: no lugar do card, como as outras (D-951). Ela ocupava o meio da
 * tela sob um scrim de 70%; agora segue a posição ou a caixa do canal no vídeo
 * cheio e a zona dos cards na compartilhada.
 */
export const CenaChamadaFinalLimpo: FC<Cena> = ({ cena }) => (
  <Enquadramento cena={cena}>
    <Bloco kicker={cena.contexto || "Até aqui"} titulo={cena.texto || "A live completa está no canal"} corpo={cena.subtexto} />
  </Enquadramento>
);
