import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

// D-1297: a mensagem crua de um erro ("Failed to fetch", "500 Internal Server Error — {...}") não
// é texto de tela. Quem mostra um erro passa por `mensagemErro`, que sabe ler as duas.

const CRU = /\b(error|erro|err|e|failed)\b\??\.message\b|\bas Error\)\??\.message\b/;
// O erro do `JSON.parse` de um texto colado pelo operador: não vem do backend.
const JSON_COLADO = /JSON inválido/;

// Quem traduz a mensagem precisa lê-la.
const TRADUTORES = ['src/lib/mensagemErro.ts', 'src/features/shorts/shortsApi.ts'];

// Três linhas seguem cruas porque um teste anterior fixa o texto ou a forma delas; mudar o
// teste pede autorização do dono (D-925). Cada uma vale só para a linha citada.
const FIXADAS_POR_TESTE: Record<string, string> = {
  // editorEditState.test.ts: "Não consegui salvar os ajustes (Failed to fetch)"
  'src/features/editor/editorEditState.ts': "const motivo = erro instanceof Error ? erro.message : 'erro';",
  // PublicarTiktokModal.test.tsx: mensagemDoEnvio devolve "Failed to fetch"
  'src/features/projeto-detalhe/PublicarTiktokModal.tsx':
    "return erro instanceof Error ? erro.message : 'não consegui subir';",
  // acoesDoWorkspace.test.ts: confere a forma da chamada no texto do código
  'src/features/projeto-detalhe/useWorkspaceProjeto.tsx':
    "notify(erro instanceof Error ? erro.message : 'Não consegui abrir a pasta.', {",
};

const arquivos = execFileSync('git', ['ls-files', 'src'], { encoding: 'utf-8' })
  .split('\n')
  .filter((f) => /\.tsx?$/.test(f) && !/__tests__|\.test\./.test(f) && !TRADUTORES.includes(f));

const linhasCruas = arquivos.flatMap((arquivo) =>
  readFileSync(arquivo, 'utf-8')
    .split(/\r?\n/)
    .map((linha) => ({ arquivo, linha: linha.trim() }))
    .filter(({ linha }) => CRU.test(linha) && !JSON_COLADO.test(linha)),
);

describe('D-1297 · nenhuma tela mostra a mensagem crua do erro', () => {
  it('quem mostra um erro usa mensagemErro', () => {
    expect(linhasCruas.filter(({ arquivo, linha }) => FIXADAS_POR_TESTE[arquivo] !== linha)).toEqual([]);
  });

  it('a lista de linhas fixadas só diminui', () => {
    expect(linhasCruas).toHaveLength(Object.keys(FIXADAS_POR_TESTE).length);
  });
});
