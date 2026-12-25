// Tira um PNG de uma composição do Remotion a partir do pacote do webpack.
//
// É o miolo dos três geradores que o backend chama (capa do TikTok, palco do
// YouTube e palco do short). Eles só dizem QUAL entry e QUAL composição; o
// contrato de linha de comando é um só:
//
//   node scripts/gen-<nome>.mjs [outPath] [propsJsonPath] [pacoteDir]
//
// Sem `pacoteDir`, o `remotion still` empacota o entry cru a cada imagem. O cache
// do webpack alivia as seguidas, mas o CLI do Remotion guarda o de UM entry por
// vez: empacotar outro apaga este (`setup-cache.js`) e a conta volta cheia.
// Com `pacoteDir`, o pacote é montado uma vez por versão do renderer (D-963).
import { execSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  renameSync,
  rmSync,
  statSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repo = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const renderer = resolve(repo, "video-renderer");

// Guarda o pacote anterior: o fingerprint muda com o canal, e um still de outro
// render pode estar lendo dele agora.
const PACOTES_ANTERIORES_GUARDADOS = 1;

// `usaPublic: false` monta o pacote sem a cópia de `video-renderer/public/` (o
// mascote do canal, ~160 MB). Só para composição que não chama `staticFile`.
export function gerarStill({ entry, composicao, saidaDeTeste, usaPublic = true }) {
  const [saida, props, pasta] = process.argv.slice(2);
  const entryAbsoluto = resolve(renderer, entry);
  const out = resolve(repo, saida ?? saidaDeTeste);
  const pacote = pasta ? resolve(repo, pasta) : null;
  mkdirSync(dirname(out), { recursive: true });

  if (pacote && !existsSync(join(pacote, "index.html"))) {
    montarPacote(entryAbsoluto, pacote, usaPublic);
  }

  const propsArg = props ? ` --props="${resolve(repo, props)}"` : "";
  console.log(`-> ${out}`);
  remotion(
    `still "${pacote ?? entryAbsoluto}" ${composicao} "${out}"${propsArg} --image-format=png`,
  );
  console.log(`${composicao} gerado.`);
}

// D-529: a saída é capturada e reescrita por aqui para o motivo da falha chegar
// ao log do backend. Com `inherit`, vinha só o stack trace do Node dizendo
// "Command failed".
function remotion(comando) {
  try {
    execSync(`npx remotion ${comando} --log=error`, {
      cwd: renderer,
      stdio: ["ignore", "pipe", "pipe"],
      maxBuffer: 64 * 1024 * 1024,
    });
  } catch (erro) {
    const saida = [erro.stdout?.toString(), erro.stderr?.toString()]
      .filter(Boolean)
      .join("\n")
      .trim();
    console.error(saida || `O Remotion falhou sem escrever nada na saida: ${erro.message}`);
    process.exit(erro.status ?? 1);
  }
}

// Monta numa pasta temporária e só então troca: um node morto no meio do
// webpack não deixa pacote pela metade com cara de pronto. O backend garante
// que só um node monta por vez; os pacotes de versões antigas saem aqui.
function montarPacote(entry, destino, usaPublic) {
  const temporario = `${destino}.tmp-${process.pid}`;
  rmSync(temporario, { recursive: true, force: true });
  mkdirSync(dirname(destino), { recursive: true });
  const publicVazia = usaPublic ? null : mkdtempSync(join(tmpdir(), "public-vazia-"));
  // No `exit`, porque a falha do Remotion encerra o processo no meio.
  if (publicVazia) process.on("exit", () => rmSync(publicVazia, { recursive: true, force: true }));
  const publicArg = publicVazia ? ` --public-dir="${publicVazia}"` : "";
  remotion(`bundle "${entry}" --out-dir="${temporario}"${publicArg}`);
  rmSync(destino, { recursive: true, force: true });
  renameSync(temporario, destino);
  apagarPacotesAntigos(destino);
}

// Limpeza é faxina: arquivo preso no Windows não pode derrubar o PNG que acabou
// de ganhar pacote.
function apagarPacotesAntigos(destino) {
  const raiz = dirname(destino);
  const antigos = readdirSync(raiz)
    .filter((nome) => nome !== basename(destino))
    .map((nome) => ({ caminho: join(raiz, nome), temporario: nome.includes(".tmp-") }))
    .map((item) => ({ ...item, idade: statSync(item.caminho).mtimeMs }))
    .sort((a, b) => b.idade - a.idade);
  const guardados = antigos.filter((item) => !item.temporario).slice(0, PACOTES_ANTERIORES_GUARDADOS);
  for (const item of antigos) {
    if (guardados.includes(item)) continue;
    try {
      rmSync(item.caminho, { recursive: true, force: true, maxRetries: 3 });
    } catch (erro) {
      console.warn(`pacote antigo nao apagado (${item.caminho}): ${erro.message}`);
    }
  }
}
