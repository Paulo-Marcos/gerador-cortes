import { useEffect, useRef, type RefObject } from 'react';
import { YoutubeBackground } from '@/shared/palco/youtubeBackgrounds';
import {
  DEFAULT_YOUTUBE_BACKGROUND,
  YOUTUBE_BACKGROUND_IDS,
  type YoutubeBackgroundId,
} from '@/shared/palco/youtubeLayout';
import {
  CardChrome,
  StageChrome,
  buildChromePaths,
  chromeClipPath,
} from '@/shared/palco/youtubeChrome';
import { desenharColagem, type ColagemNaPrevia } from './colagemNaPrevia';
import { EcoDaPrevia } from './EcoDaPrevia';
import type { PlanoDesenhavel } from './shortsApi';
import {
  CabecalhoDoCanal,
  COR_DO_FUNDO,
  RAIO_DA_JANELA_DO_SHORT,
  FundoLimpo,
  SombraDaJanela,
  janelaComContorno,
  posicaoDoCabecalhoNoShortDe,
  raioDaJanela,
  temEcoNoShort,
  type ComponentesDoPalco,
} from '@/shared/palco/palcoLimpo';
import { usePalcoParaPrevia } from '@/features/channels/useChannels';

// E-036/D-489: o palco desenhado ao vivo, como o arquivo vai sair.
//
// ## D-549: a prévia mostrava uma moldura que o arquivo não teria
//
// Ela pintava as faixas do canal como retângulos de COR CHAPADA e o fundo como
// uma cor da paleta. O arquivo nunca teve isso: o render sobrepõe um PNG com a
// textura editorial do canal, chrome e molduras (D-508). Duas telas do mesmo
// short discordando — e a que o operador julga é esta.
//
// O horizontal já resolvia isso, e resolvia do jeito certo: a prévia de cenas
// (`CenasRemotionPreview`) monta `YoutubeBackground` como CAMADA REACT, com os
// mesmos componentes que o renderer usa. Existe uma cópia deles no frontend
// exatamente para isso.
//
// Então esta prévia passou a compor as mesmas três camadas do
// `palco-short-entry.tsx`:
//
//   1. fundo editorial com textura   (atrás de tudo)
//   2. o vídeo, recortado nos slots  (canvas — transparente fora deles)
//   3. chrome: moldura das janelas e trilho do palco
//
// ## Por que o vídeo continua em canvas
//
// O `drawImage` tem exatamente a semântica do crop + scale + overlay do ffmpeg:
// retângulo de origem, retângulo de destino, área de clip. O backend manda os
// três números por recorte e a tela só os aplica — a conta continua sendo uma
// só, no domínio. Trocar isso por DOM criaria a segunda implementação da
// geometria, que é o risco que este épico existe para evitar.
//
// O que mudou é que o canvas parou de pintar FUNDO. Ele agora é transparente
// fora dos recortes, e é isso que deixa a textura aparecer por baixo — do mesmo
// jeito que o PNG do render tem as janelas vazadas.

interface Props {
  plano: PlanoDesenhavel;
  /** O player que o operador está scrubbing — a fonte dos quadros. */
  video: RefObject<HTMLVideoElement | null>;
  children?: React.ReactNode;
  /** D-937: o quadro da prévia, para o cabeçalho se arrastar medido nele. */
  quadroRef?: RefObject<HTMLDivElement | null>;
  /** RN-88: a imagem do short já no tempo da voz. */
  colagem?: ColagemNaPrevia;
}

/** O mesmo recorte das janelas do palco vertical (`OPTS_COM_MARGEM`). */
const OPTS_DA_JANELA = { radius: 26, chamferTR: 58, chamferBR: 32, offset: 10 };
const OPTS_COLADA = { radius: 0, chamferTR: 0, chamferBR: 0, offset: 8 };

/** O trilho do chrome, em px do quadro — espelha `StageChrome pad` do renderer. */
const PAD_DO_TRILHO = 40;

export function PalcoPrevia({ plano, video, children, quadroRef, colagem }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  // D-911: o estilo do palco vem do canal ativo (ver `CamadaDoPalcoLimpo`).
  const componentes = usePalcoParaPrevia();
  const limpo = componentes.estilo === 'limpo';
  // No limpo o recorte recua das bordas pelo contorno do canal; fora dele, nulo.
  useDesenhoDosRecortes(canvas, plano, video, limpo ? componentes.contorno_short : null, colagem);

  const { largura, altura } = plano.canvas;
  const comMoldura = plano.moldura !== 'nenhuma';
  // D-554: um `as YoutubeBackgroundId` no id que vem do backend era uma
  // promessa que o TypeScript não tinha como cobrar. O dia em que ela foi
  // quebrada — um preset antigo trazia a chave de paleta "verdeProfundo" no
  // campo que virou textura — o componente de fundo recebeu um id sem
  // componente, devolveu `undefined`, e a tela inteira dos shorts caiu.
  //
  // O backend já não deixa mais o id inválido sair, e mesmo assim a checagem
  // fica aqui: é a prévia que morre se ela falhar, e uma prévia com a textura
  // errada é infinitamente melhor que uma tela em branco.
  const textura = (YOUTUBE_BACKGROUND_IDS as readonly string[]).includes(plano.fundo_editorial)
    ? (plano.fundo_editorial as YoutubeBackgroundId)
    : DEFAULT_YOUTUBE_BACKGROUND;

  return (
    <div ref={quadroRef}
      // `h-full w-auto` + aspectRatio: a altura vem da linha (que o player
      // define) e a largura sai da proporcao. Sem a altura definida, um
      // contentor que so tem aspect-ratio colapsa para largura zero.
      className="relative h-full w-auto overflow-hidden rounded-[10px]"
      // O container é um container de consulta para a legenda se dimensionar
      // em `cqw`, como faz sobre a máscara.
      //
      // D-559: e o fundo é PRETO só quando há moldura — ali a textura cobre e a
      // cor não aparece nem no arquivo. Sem moldura não há PNG, e o que o
      // ffmpeg pinta debaixo de tudo é justamente `plano.fundo`, a cor da
      // paleta do canal. Isso não fazia diferença enquanto a janela cobria o
      // quadro inteiro; passou a fazer agora que ela pode encolher, e um preto
      // aqui contra uma cor lá seria a divergência da D-549 de novo, só que do
      // outro lado.
      style={{
        aspectRatio: `${largura} / ${altura}`,
        containerType: 'inline-size',
        background: comMoldura ? (limpo ? COR_DO_FUNDO : '#000') : plano.fundo,
      }}
    >
      {/* Camada 1 — o fundo editorial do canal. O mesmo id que o render manda
          para o PNG, então a textura aqui é a textura de lá. No estilo limpo
          (D-911) o fundo é chapado, e o que vai por baixo do vídeo é a sombra
          das janelas e o cabeçalho na faixa. */}
      {comMoldura &&
        (limpo ? (
          <CamadaDoPalcoLimpo largura={largura} altura={altura} plano={plano} componentes={componentes} video={video} />
        ) : (
          <div className="absolute inset-0">
            <YoutubeBackground fundo={textura} />
          </div>
        ))}

      {/* Camada 2 — o vídeo nos slots, transparente no resto. */}
      <canvas
        ref={canvas}
        width={largura}
        height={altura}
        className="absolute inset-0 h-full w-full"
      />

      {/* Camada 3 — o chrome: a moldura de cada janela e o trilho do palco.
          Em px do QUADRO, escalados junto com ele por `viewBox`. */}
      {comMoldura && !limpo && (
        <svg
          viewBox={`0 0 ${largura} ${altura}`}
          className="pointer-events-none absolute inset-0 h-full w-full"
          aria-hidden
        >
          <foreignObject x={0} y={0} width={largura} height={altura}>
            <div style={{ position: 'relative', width: largura, height: altura }}>
              {plano.recortes.map((recorte) => (
                <div
                  key={`${recorte.janela.x}-${recorte.janela.y}-${recorte.janela.w}`}
                  style={{
                    position: 'absolute',
                    left: recorte.janela.x,
                    top: recorte.janela.y,
                    width: recorte.janela.w,
                    height: recorte.janela.h,
                  }}
                >
                  {/* D-559: linha fina e SEM brackets — os mesmos parâmetros
                      da camada 3 do `palco-short-entry.tsx`.

                      A prévia usava os defaults (`outlineScale` 1 e brackets
                      ligados), então cada janela vinha com um contorno três
                      vezes mais grosso que o do arquivo, mais quatro cantos que
                      o arquivo não tem. Com a janela encolhida isso encostou no
                      trilho do palco e virou o que se via: duas bordas, uma
                      dentro da outra. Os cantos são a assinatura do PALCO; o
                      que a janela leva é só o fio que a separa do fundo. */}
                  <CardChrome
                    width={recorte.janela.w}
                    height={recorte.janela.h}
                    opts={optsDa(recorte.janela, largura, altura)}
                    outlineScale={0.3}
                    showBrackets={false}
                  />
                </div>
              ))}
              {/* D-558: o quadro VAI JUNTO. Sem ele o trilho saia com a
                  geometria do horizontal (1920x1080) dentro de um quadro em pe
                  — a "borda que nao contorna nada". O renderer sempre passou;
                  era esta copia que nao sabia perguntar. */}
              <StageChrome pad={PAD_DO_TRILHO} canvasW={largura} canvasH={altura} />
            </div>
          </foreignObject>
        </svg>
      )}

      {children}
    </div>
  );
}

/**
 * O chanfro desta janela — o mesmo `optsDa` do `palco-short-entry.tsx`.
 *
 * Uma janela colada nas bordas não leva canto arredondado: arredondar uma
 * janela de tela cheia deixaria quatro cantos de fundo aparecendo num short que
 * era para ser, justamente, tela cheia.
 *
 * D-559: virou função porque agora tem DOIS leitores — o clip do canvas e o
 * contorno do chrome. Enquanto era uma expressão repetida, nada impedia os dois
 * de discordarem, e a divergência apareceria como uma sobra de vídeo do lado de
 * fora da linha.
 */
function optsDa(
  r: { x: number; y: number; w: number; h: number },
  largura: number,
  altura: number,
): typeof OPTS_DA_JANELA {
  const colada = r.x <= 1 && r.y <= 1 && r.w >= largura - 1 && r.h >= altura - 1;
  return colada ? OPTS_COLADA : OPTS_DA_JANELA;
}

/** O recorte da janela no canvas: o chanfro do canal ou, no limpo, o canto arredondado. */
function caminhoDaJanela(
  r: { x: number; y: number; w: number; h: number },
  todas: { x: number; y: number; w: number; h: number }[],
  quadro: { largura: number; altura: number },
  contornoLimpo: number | null,
): Path2D {
  const { largura, altura } = quadro;
  if (contornoLimpo === null) {
    return new Path2D(buildChromePaths(r.w, r.h, optsDa(r, largura, altura)).main);
  }
  // D-911: no limpo o buraco recua das bordas (o contorno do fundo), como no PNG.
  const buraco = janelaComContorno(r, todas, largura, altura, contornoLimpo);
  const caminho = new Path2D();
  caminho.roundRect(
    buraco.x - r.x,
    buraco.y - r.y,
    buraco.w,
    buraco.h,
    raioDaJanela(buraco, largura, altura, RAIO_DA_JANELA_DO_SHORT),
  );
  return caminho;
}

/**
 * O que o palco limpo põe POR BAIXO do vídeo (D-911): a sombra de cada janela e
 * o cabeçalho do canal na faixa acima da primeira — o canvas é transparente ali,
 * então o cabeçalho aparece mesmo estando nesta camada. Em px do quadro,
 * escalados pelo `viewBox`, como o chrome.
 */
function CamadaDoPalcoLimpo({
  largura,
  altura,
  plano,
  componentes,
  video,
}: {
  largura: number;
  altura: number;
  plano: PlanoDesenhavel;
  componentes: ComponentesDoPalco;
  video: RefObject<HTMLVideoElement | null>;
}) {
  // D-936: as janelas do RENDER (o que o vídeo ocupa), não o slot reservado —
  // em CABER os dois diferem pela tarja, e a prévia mentia os pixels dela.
  const todas = plano.recortes.map((recorte) => recorte.janela);
  const posicao = posicaoDoCabecalhoNoShortDe(
    componentes,
    todas,
    largura,
    altura,
    componentes.contorno_short,
  );
  // D-913: com eco, o fundo é o vídeo desfocado por baixo, e não a textura.
  const eco = temEcoNoShort(componentes);
  return (
    <>
    {eco ? <EcoDaPrevia plano={plano} video={video} /> : null}
    <svg
      viewBox={`0 0 ${largura} ${altura}`}
      className="pointer-events-none absolute inset-0 h-full w-full"
      aria-hidden
    >
      <foreignObject x={0} y={0} width={largura} height={altura}>
        <div style={{ position: 'relative', width: largura, height: altura }}>
          {eco ? null : <FundoLimpo fundo={componentes.fundo} marcas={componentes.marcas} />}
          {todas.map((janela) => {
            const buraco = janelaComContorno(janela, todas, largura, altura, componentes.contorno_short);
            return (
              <SombraDaJanela
                key={`${janela.x}-${janela.y}-${janela.w}`}
                janela={buraco}
                raio={raioDaJanela(buraco, largura, altura, RAIO_DA_JANELA_DO_SHORT)}
              />
            );
          })}
          {posicao ? (
            <CabecalhoDoCanal
              x={posicao.x}
              y={posicao.y}
              escala={componentes.cabecalho.escala}
              nome={componentes.cabecalho.nome}
              handle={componentes.cabecalho.handle}
              imagemSrc={componentes.cabecalho.imagemUrl || undefined}
              comPilula={posicao.sobreOVideo}
            />
          ) : null}
        </div>
      </foreignObject>
    </svg>
    </>
  );
}

/** O loop que pinta os recortes do vídeo no canvas, quadro a quadro. */
function useDesenhoDosRecortes(
  canvas: RefObject<HTMLCanvasElement | null>,
  plano: PlanoDesenhavel,
  video: RefObject<HTMLVideoElement | null>,
  contornoLimpo: number | null,
  colagem?: ColagemNaPrevia,
) {
  useEffect(() => {
    const tela = canvas.current;
    const ctx = tela?.getContext('2d');
    if (!tela || !ctx) return;

    let vivo = true;

    const desenhar = () => {
      if (!vivo) return;
      requestAnimationFrame(desenhar);

      const fonte = video.current;
      // `readyState < 2` = ainda não há quadro decodificado. Desenhar aqui
      // levanta InvalidStateError em alguns navegadores e pinta lixo nos
      // outros.
      if (!fonte || fonte.readyState < 2) return;

      // LIMPA, não preenche: o que estiver fora dos recortes tem de deixar a
      // textura do fundo aparecer, como as janelas vazadas do PNG do render.
      ctx.clearRect(0, 0, tela.width, tela.height);
      const todas = plano.recortes.map((recorte) => recorte.janela);

      for (const recorte of plano.recortes) {
        const { origem, destino, janela } = recorte;
        ctx.save();
        // O clip é o que faz o excesso do COBRIR ficar de fora — o destino
        // começa fora do slot de propósito, exatamente como no filtergraph.
        //
        // D-559: e o clip é o CHANFRO, não um retângulo.
        //
        // O canto superior direito do chrome é cortado na diagonal (e o
        // inferior direito também, mais discreto). Com `ctx.rect` o vídeo
        // mantinha os cantos quadrados e escapava POR FORA da linha ali —
        // "no canto direito a imagem está passando da borda". O arquivo nunca
        // teve isso: o `palco-short-entry.tsx` vaza as janelas do PNG com
        // `buildChromePaths(...).main`, este mesmo desenho.
        //
        // `Path2D` aceita a string de path do SVG, então a forma é literalmente
        // a mesma dos dois lados — nada de reimplementar o chanfro em canvas.
        // De `plano.canvas`, e não das constantes desestruturadas lá embaixo:
        // o efeito depende de `plano`, e ler daqui mantém a dependência única.
        ctx.translate(janela.x, janela.y);
        ctx.clip(caminhoDaJanela(janela, todas, plano.canvas, contornoLimpo));
        // Volta ao referencial do quadro: o clip já ficou gravado onde estava,
        // e `destino` vem em coordenadas do canvas.
        ctx.translate(-janela.x, -janela.y);
        ctx.drawImage(
          fonte,
          origem.x,
          origem.y,
          origem.w,
          origem.h,
          destino.x,
          destino.y,
          destino.w,
          destino.h,
        );
        if (colagem) desenharColagem(ctx, recorte, colagem);
        ctx.restore();
      }
    };

    requestAnimationFrame(desenhar);
    return () => {
      vivo = false;
    };
  }, [canvas, plano, video, contornoLimpo, colagem]);
}

export { chromeClipPath };
