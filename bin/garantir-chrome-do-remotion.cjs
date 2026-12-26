// Garante que o Chrome do Remotion está baixado e abre.
//
//   node bin/garantir-chrome-do-remotion.cjs     (depois do `npm ci` do video-renderer)
//
// Quem diz onde o navegador mora é o Remotion: a pasta já mudou de uma versão para
// outra (a 4.0.551 criou uma por versão do Chrome), e um caminho fixado aqui
// impedia o `dev.ps1` de subir. O `ensureBrowser()` é o mesmo que o render usa.
//
// Existe porque um Chrome pela metade não acusa erro: o render "conclui" sem gerar
// arquivo. Por isso ele é aberto com `--version` antes de o app subir.
const { spawnSync } = require("node:child_process");
const { rmSync } = require("node:fs");
const { createRequire } = require("node:module");
const { dirname, resolve } = require("node:path");

const renderer = resolve(__dirname, "..", "video-renderer");
const dizer = (mensagem) => console.log(`[chrome-do-remotion] ${mensagem}`);

function lerVersao(chrome) {
  const { status, stdout, stderr } = spawnSync(chrome, ["--version"], {
    encoding: "utf8",
    timeout: 30_000,
    windowsHide: true,
  });
  return status === 0 ? `${stdout}${stderr}`.trim() : "";
}

// Sem o VERSION o Remotion dá o navegador por ausente: apaga a pasta e baixa de novo.
// O executável fica em <versão>/<plataforma>/chrome-headless-shell-<plataforma>/.
function descartar(chrome) {
  rmSync(resolve(dirname(chrome), "..", "..", "VERSION"), { force: true });
}

async function garantir() {
  // O Remotion acha o `node_modules/.remotion` a partir da pasta corrente.
  process.chdir(renderer);
  const { ensureBrowser } = createRequire(resolve(renderer, "package.json"))("@remotion/renderer");
  let chrome;
  for (let tentativa = 1; tentativa <= 2; tentativa++) {
    ({ path: chrome } = await ensureBrowser());
    const versao = chrome && lerVersao(chrome);
    if (versao) return dizer(`OK: ${versao}`);
    if (chrome && tentativa === 1) {
      dizer("o Chrome baixado não abre; baixando de novo...");
      descartar(chrome);
    }
  }
  throw new Error(`o Chrome do Remotion não abre, mesmo baixado de novo: ${chrome}`);
}

garantir().catch((erro) => {
  console.error(`[chrome-do-remotion] ERRO: ${erro.message}`);
  process.exit(1);
});
