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

// Pasta temporária mais nova que isto pode ser de outro processo, montando agora.
// Folga sobre o prazo do backend para empacotar; mais velha, é de um node morto.
const IDADE_DE_SOBRA_MS = 60 * 60 * 1000;

const TENTATIVAS_DE_PUBLICAR = 5;

// `usaPublic: false` monta o pacote sem a cópia de `video-renderer/public/` (o
// mascote do canal, ~160 MB). Só para composição que não chama `staticFile`.
export function gerarStill({ entry, composicao, saidaDeTeste, usaPublic = true }) {
  const [saida, props, pasta] = process.argv.slice(2);
  const entryAbsoluto = resolve(renderer, entry);
  const out = resolve(repo, saida ?? saidaDeTeste);
  const pacote = pasta ? resolve(repo, pasta) : null;
  mkdirSync(dirname(out), { recursive: true });

  if (pacote && !estaPronto(pacote)) {
    montarPacote(entryAbsoluto, pacote, usaPublic);
    exigirPronto(pacote, entryAbsoluto);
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
// webpack não deixa pacote pela metade com cara de pronto. Os pacotes de
// versões antigas saem aqui.
//
// Dentro de um processo, o backend põe a montagem em fila. Entre processos (o
// pytest em paralelo) dois montam juntos: vale o de quem termina primeiro.
function montarPacote(entry, destino, usaPublic) {
  const temporario = `${destino}.tmp-${process.pid}`;
  rmSync(temporario, { recursive: true, force: true });
  mkdirSync(dirname(destino), { recursive: true });
  // No `exit`, porque a falha encerra o processo no meio.
  process.on("exit", () => apagarSemDerrubar(temporario));
  const publicVazia = usaPublic ? null : mkdtempSync(join(tmpdir(), "public-vazia-"));
  if (publicVazia) process.on("exit", () => rmSync(publicVazia, { recursive: true, force: true }));
  const publicArg = publicVazia ? ` --public-dir="${publicVazia}"` : "";
  remotion(`bundle "${entry}" --out-dir="${temporario}"${publicArg}`);
  exigirPronto(temporario, entry);
  publicar(temporario, destino);
  apagarPacotesAntigos(destino);
}

function estaPronto(pacote) {
  return existsSync(join(pacote, "index.html"));
}

// O `remotion bundle` pode sair com 0 sem ter escrito o pacote: se o webpack nunca
// responde, o Node fica sem trabalho e encerra como se tudo tivesse dado certo. E o
// `still` sobre uma pasta sem `index.html` acusa uma composição que não existe.
function exigirPronto(pasta, entry) {
  if (estaPronto(pasta)) return;
  const conteudo = existsSync(pasta) ? readdirSync(pasta).join(", ") || "vazia" : "nao existe";
  console.error(
    `Pacote do Remotion incompleto: o empacotamento de ${entry} terminou sem erro, mas falta ` +
      `o index.html em ${pasta} (pasta: ${conteudo}). A proxima geracao monta o pacote de novo.`,
  );
  process.exit(1);
}

// Pacote pronto nunca é trocado: outro processo pode estar lendo dele agora. Por
// isso o `rename` vem primeiro, sem conferir nem apagar antes: ele não passa por
// cima de pasta com conteúdo, e entre conferir e apagar o outro publicaria.
//
// A repetição é para quando o outro mexe no destino entre um passo e o seguinte.
function publicar(temporario, destino) {
  let falha;
  for (let tentativa = 0; tentativa < TENTATIVAS_DE_PUBLICAR; tentativa++) {
    try {
      renameSync(temporario, destino);
      return;
    } catch (erro) {
      falha = erro;
    }
    if (estaPronto(destino)) {
      apagarSemDerrubar(temporario);
      return;
    }
    tirarQuebradoDaFrente(destino);
  }
  throw falha;
}

// Move em vez de apagar no lugar, e confere o que moveu: se o outro publicou
// nesse meio-tempo, o pacote é bom e volta.
function tirarQuebradoDaFrente(destino) {
  const retirado = `${destino}.tmp-${process.pid}-retirado`;
  try {
    renameSync(destino, retirado);
    if (estaPronto(retirado)) renameSync(retirado, destino);
  } catch {
    // Outro processo tirou, ou publicou, antes. A próxima tentativa vê como ficou.
  }
  apagarSemDerrubar(retirado);
}

function apagarPacotesAntigos(destino) {
  const raiz = dirname(destino);
  const antigos = readdirSync(raiz)
    .filter((nome) => nome !== basename(destino))
    .map((nome) => ({ caminho: join(raiz, nome), temporario: nome.includes(".tmp-") }))
    .map((item) => ({ ...item, data: dataDaPasta(item.caminho) }))
    .filter((item) => item.data !== null)
    .sort((a, b) => b.data - a.data);
  const guardados = antigos.filter((item) => !item.temporario).slice(0, PACOTES_ANTERIORES_GUARDADOS);
  for (const item of antigos) {
    if (guardados.includes(item)) continue;
    if (item.temporario && Date.now() - item.data < IDADE_DE_SOBRA_MS) continue;
    if (item.temporario) apagarSemDerrubar(item.caminho);
    else apagarPacoteInteiro(item.caminho);
  }
}

// Sai do lugar antes de ser apagado: uma limpeza interrompida no meio deixaria o
// `index.html` sem o resto, e esse pacote passaria por pronto para sempre. No
// Windows, pasta em uso não se move, e então fica como está.
function apagarPacoteInteiro(pacote) {
  const retirado = `${pacote}.tmp-${process.pid}-retirado`;
  try {
    renameSync(pacote, retirado);
  } catch (erro) {
    console.warn(`pacote antigo nao apagado (${pacote}): ${erro.message}`);
    return;
  }
  apagarSemDerrubar(retirado);
}

// `null` quando não dá para ler: a pasta sumiu depois de listada ou, no Windows,
// está sendo excluída por outro processo.
function dataDaPasta(caminho) {
  try {
    return statSync(caminho).mtimeMs;
  } catch {
    return null;
  }
}

// Limpeza é faxina: arquivo preso no Windows não pode derrubar o PNG que acabou
// de ganhar pacote.
function apagarSemDerrubar(caminho) {
  try {
    rmSync(caminho, { recursive: true, force: true, maxRetries: 3 });
  } catch (erro) {
    console.warn(`pacote antigo nao apagado (${caminho}): ${erro.message}`);
  }
}
