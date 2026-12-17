// A pasta temporária do bruto: some quando o job acaba, acabe como acabar (D-1298).
const fs = require("fs");
const path = require("path");
const { clockNow } = require("../worker_time.js");

/**
 * Apaga a `tmp_rerender_<id>_*` que o backend criou na pasta do corte para os
 * pedaços do vídeo (`pasta_de_rerender.py`).
 *
 * Mora no worker, e não em quem criou, porque o backend desiste de esperar aos
 * 10 minutos com o ffmpeg ainda cortando: só aqui se sabe que o processo acabou.
 *
 * As tentativas cobrem o Windows soltando os arquivos de um processo recém-morto.
 * O que ainda assim ficar, a varredura do boot do backend recolhe.
 */
async function apagarPastaDeRerender({ id, cwd }) {
  const prefixo = `tmp_rerender_${id}_`;
  let nomes = [];
  try {
    nomes = fs.readdirSync(cwd).filter((nome) => nome.startsWith(prefixo));
  } catch (_) {
    return; // sem a pasta de trabalho não há o que apagar
  }
  for (const nome of nomes) {
    try {
      await fs.promises.rm(path.join(cwd, nome), {
        recursive: true,
        force: true,
        maxRetries: 5,
        retryDelay: 200,
      });
    } catch (e) {
      console.warn(`[${clockNow()}] ⚠️ Não foi possível apagar ${nome}: ${e.message}`);
    }
  }
}

module.exports = { apagarPastaDeRerender };
