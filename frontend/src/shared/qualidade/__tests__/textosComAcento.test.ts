import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import ts from 'typescript';
import { expect, it } from 'vitest';

// Texto de tela se escreve com acento. A lista é de palavras que, sem ele, não existem em
// português: "esta", "so" de código e "publica" ficam de fora para não acusar o que está certo.
const SEM_ACENTO =
  /(?<![\p{L}\d_\-./$])(nao|voce|tambem|ate|ja|sera|serao|video|audio|titulo|inicio|proximo|padrao|nivel|disponive(?:l|is)|possivel|numeric[oa]|historic[oa]|automatic[oa]|tecnic[oa]|biografic[oa]s?|proprio|robo|valido|invalido|enfase|media|regiao|versao|revisao|referencia|concorrencia|\p{L}{2,}(?:cao|coes))(?![\p{L}\d_\-/(=])/iu;

/** Presos por teste existente, que é contrato: saem daqui quando o dono liberar a troca. */
const PRESOS = [
  'Metadados ainda nao gerados',
  'Buscar retratos das fichas biograficas',
  'Nenhuma ficha biografica para buscar',
  'Enfase',
  'trecho ja marcado',
  'trechos ja marcados',
  'Remover padrao',
  'Cenas geradas, aguardando validacao',
  'Ainda nao publicado',
  'Sem o bruto este corte nao gera mais nenhum short, e os candidatos que ja',
  'ja publiquei',
];
/** Fora daqui: contrato da API, prompt para a IA, exemplo de JSON e os Atalhos (#634). */
const FORA = /contract\.ts$|manualPrompt\.ts$|(Trechos|Cenas)ManualModal\.tsx$|shared\/atalhos\/|\/__tests__\/|\.test\.tsx?$/;

const RAIZ = resolve(__dirname, '../../..');

/** O que parece texto: tem espaço, é do JSX ou começa com maiúscula (nome de tipo, `LinhaDoCorte`, não). */
function textosDaTela(arquivo: string, fonte: string): string[] {
  const textos: string[] = [];
  const visitar = (no: ts.Node) => {
    const partes = ts.isTemplateHead(no) || ts.isTemplateMiddle(no) || ts.isTemplateTail(no);
    if (ts.isStringLiteralLike(no) || ts.isJsxText(no) || partes) {
      const texto = no.text.trim().replace(/\s+/g, ' ');
      if (/\s/.test(texto) || ts.isJsxText(no) || /^[A-Z][^A-Z]*$/.test(texto)) textos.push(texto);
    }
    ts.forEachChild(no, visitar);
  };
  visitar(ts.createSourceFile(arquivo, fonte, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX));
  return textos;
}

const semAcento = (arquivo: string, fonte: string) =>
  textosDaTela(arquivo, fonte).filter((t) => SEM_ACENTO.test(t) && !PRESOS.some((p) => t === p));

it('a régua acusa o texto sem acento e deixa passar o certo e o que é código', () => {
  const fonte = "const a = <p title='Tipos disponiveis'>Ainda nao ha {x['nao']} Vídeo</p>; const b = 'video';";
  expect(semAcento('a.tsx', fonte)).toEqual(['Tipos disponiveis', 'Ainda nao ha']);
});

it('nenhum texto da tela sai sem acento', () => {
  const achados = (readdirSync(RAIZ, { recursive: true }) as string[])
    .map((nome) => relative(RAIZ, join(RAIZ, nome)).replaceAll('\\', '/'))
    .filter((nome) => /\.tsx?$/.test(nome) && !FORA.test(nome))
    .flatMap((nome) => semAcento(nome, readFileSync(join(RAIZ, nome), 'utf8')).map((t) => `${nome}: ${t}`));
  expect(achados).toEqual([]);
});
