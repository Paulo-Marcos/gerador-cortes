// Rasteriza o palco do SHORT (fundo + chrome + molduras) em PNG 1080x1920 via
// Remotion still, com as janelas de vídeo TRANSPARENTES. O FFmpeg empilha esse
// PNG POR CIMA do vídeo composto (E-038, D-508).
//
//   node scripts/gen-short-palco.mjs [outPath] [propsJsonPath] [pacoteDir]
//
// Sem args: gera um PNG de teste com os defaults em .tmp/palco-short-test.png,
// para inspecionar a transparência antes de plugar no pipeline.
//
// O backend é dono da chave de cache e do caminho de saída, e o gerador só recebe
// onde escrever: evita hash divergente entre Python e JS.
import { gerarStill } from "./still-do-pacote.mjs";

gerarStill({
  entry: "src/youtube-bg/palco-short-entry.tsx",
  composicao: "ShortPalco",
  saidaDeTeste: ".tmp/palco-short-test.png",
});
