// Rasteriza o "palco" (fundo + chrome + molduras + placa) em PNG 1920x1080 via
// Remotion still, com as janelas de vídeo TRANSPARENTES (Variante A da F-020).
// O FFmpeg empilha esse PNG POR CIMA dos vídeos no render final.
//
//   node scripts/gen-youtube-palco.mjs [outPath] [propsJsonPath] [pacoteDir]
//
// Sem args: gera um PNG de teste com os defaults em .tmp/palco-test.png p/
// inspecionar a transparência antes de plugar no pipeline.
import { gerarStill } from "./still-do-pacote.mjs";

gerarStill({
  entry: "src/youtube-bg/palco-entry.tsx",
  composicao: "YoutubePalco",
  saidaDeTeste: ".tmp/palco-test.png",
});
