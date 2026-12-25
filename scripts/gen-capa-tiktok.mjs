// Rasteriza a CAPA VERTICAL do TikTok em PNG 1080x1920 via Remotion still
// (D-519).
//
//   node scripts/gen-capa-tiktok.mjs [outPath] [propsJsonPath] [pacoteDir]
//
// Sem args: gera uma capa de teste com os defaults em .tmp/capa-tiktok-test.png,
// para conferir tipografia e o quadrado seguro antes de plugar no backend.
//
// O backend é dono do caminho de saída e da geometria; o gerador só recebe onde
// escrever.
import { gerarStill } from "./still-do-pacote.mjs";

gerarStill({
  entry: "src/youtube-bg/capa-tiktok-entry.tsx",
  composicao: "CapaTikTok",
  saidaDeTeste: ".tmp/capa-tiktok-test.png",
  // A arte chega nos props, em data URI; a capa não lê nada de `public/`.
  usaPublic: false,
});
