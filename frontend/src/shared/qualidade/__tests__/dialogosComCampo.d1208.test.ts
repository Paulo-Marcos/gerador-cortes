// D-1208 (DIRECAO §8.2 Formulário): "sair com alteração pendente pede confirmação". Todo
// diálogo com campo declara pendência, ou está na lista abaixo com o motivo. Diálogo
// novo com campo e sem declaração reprova aqui.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { criarLeitorDeDialogos, lerDoDisco, type DialogoLido } from './dialogosComCampo';

const SRC = path.resolve(__dirname, '../../..');

const GUARDA_O_RASCUNHO = 'o JSON colado fica na caixa fechada e volta ao reabrir; só sai quando é importado';
const SO_ESCOLHE = 'só escolhe como rodar a ação: não há texto nem dado a perder';

/** `arquivo::dono` → por que sair desta caixa não pede confirmação. */
const SEM_PENDENCIA: Record<string, string> = {
  'features/editor/fase1/TrechosManualModal.tsx::TrechosManualModal': GUARDA_O_RASCUNHO,
  'features/editor/fase2/CenasManualModal.tsx::CenasManualModal': GUARDA_O_RASCUNHO,
  'features/post-production/RenderStepsModal.tsx::RenderStepsModal': SO_ESCOLHE,
  'features/projeto-detalhe/DialogosDaLinha.tsx::LiberarPublicacaoDialog': SO_ESCOLHE,
};

/** Quem usa o Dialog do Radix sem o `Dialog` do app (e por isso fora do guarda). */
const RADIX_DIRETO: Record<string, string> = {
  'components/ui/dialog.tsx': 'é o próprio Dialog do app',
  'upgrade/PaletaDeComandos.tsx': 'a busca de comandos: o texto digitado não é dado a salvar',
};

function rastreados(): string[] {
  return execFileSync('git', ['ls-files', '.'], { cwd: SRC, encoding: 'utf8', timeout: 60_000 })
    .split('\n')
    .filter((f) => /\.tsx?$/.test(f) && !/__tests__|\.test\./.test(f));
}

const chave = (d: DialogoLido) => `${d.arquivo}::${d.dono}`;
/** Na caixa própria, só a `CaixaGuardada` pergunta; no `Dialog`, vale a declaração. */
const pergunta = (d: DialogoLido) => (d.proprio ? d.guardada : d.declara);

describe('o leitor dos diálogos (D-1208)', () => {
  const ler = (arquivos: Record<string, string>) =>
    criarLeitorDeDialogos((a) => arquivos[a] ?? null)('tela.tsx');
  const tela = (miolo: string, extra = '') => ({
    'tela.tsx': `import { Modal } from '@/components/ui/modal';
      import { Corpo } from './forms';
      export function Tela() { ${extra} return <Modal open onClose={f}>${miolo}</Modal>; }`,
    'forms/index.ts': `export { Corpo } from './Corpo';`,
    'forms/Corpo.tsx': `import { Nome } from './Nome'; export const Corpo = () => <div><Nome /></div>;`,
    'forms/Nome.tsx': `export function Nome() { return <input name="nome" />; }`,
  });

  it('acha o campo a três arquivos de distância e acusa a falta da declaração', () => {
    const [d] = ler(tela('<Corpo />'));
    expect(d.campos).toEqual(['forms/Nome.tsx <input name="nome">']);
    expect(pergunta(d)).toBe(false);
  });

  it('aceita o `pendente` na caixa e o gancho no miolo', () => {
    expect(ler({ ...tela(''), 'tela.tsx': `export function T() { return <Dialog pendente={x}><input /></Dialog>; }` })[0].declara).toBe(true);
    const comGancho = tela('<Corpo />');
    comGancho['forms/Nome.tsx'] = `export function Nome() { useAlteracaoPendente(true); return <input />; }`;
    expect(ler(comGancho)[0].declara).toBe(true);
  });

  it('o gancho em quem desenha a caixa não conta: ele não é descendente dela', () => {
    expect(ler(tela('<input />', 'useAlteracaoPendente(true);'))[0].declara).toBe(false);
  });

  it('segue o JSX guardado em variável e o que vai no rodapé', () => {
    const [d] = ler({
      'tela.tsx': `export function T() { const corpo = <textarea name="a" />;
        return <Modal footer={<Rodape />}>{corpo}</Modal>; }
        function Rodape() { return <select name="b" />; }`,
    });
    expect(d.campos).toEqual(['tela.tsx <select name="b">', 'tela.tsx <textarea name="a">']);
  });

  it('campo só de leitura, escondido ou botão não se edita', () => {
    const [d] = ler(tela('<><textarea readOnly /><input type="hidden" /><input type="submit" /></>'));
    expect(d.campos).toEqual([]);
  });

  it('a caixa própria só pergunta quando é a CaixaGuardada', () => {
    const caixa = (tag: string) => ler({ 'tela.tsx': `export function T() { return <${tag} role="dialog"><input /></${tag}>; }` })[0];
    expect(pergunta(caixa('div'))).toBe(false);
    expect(pergunta(caixa('CaixaGuardada'))).toBe(true);
  });
});

describe('todo diálogo com campo pede confirmação ao sair (D-1208)', () => {
  const arquivos = rastreados();
  const ler = criarLeitorDeDialogos(lerDoDisco);
  const dialogos = arquivos.filter((f) => f.endsWith('.tsx')).flatMap(ler);
  const comCampo = dialogos.filter((d) => d.campos.length > 0);

  it('a varredura enxerga os diálogos do app', () => {
    expect(comCampo.length).toBeGreaterThan(20);
  });

  it('cada um declara pendência, ou está isento com motivo', () => {
    const calados = comCampo
      .filter((d) => !pergunta(d) && !(chave(d) in SEM_PENDENCIA))
      .map((d) => `${chave(d)} → ${d.campos.join(', ')}`);
    expect(calados).toEqual([]);
  });

  it('a lista de isentos só tem quem ainda precisa dela', () => {
    const calados = new Set(comCampo.filter((d) => !pergunta(d)).map(chave));
    expect(Object.keys(SEM_PENDENCIA).filter((c) => !calados.has(c))).toEqual([]);
  });

  it('caixa que passa o miolo adiante teria o campo em quem chama: não há nenhuma', () => {
    expect(dialogos.filter((d) => d.repassaFilhos).map(chave)).toEqual([]);
  });

  it('ninguém abre um Dialog do Radix por fora do Dialog do app sem estar na lista', () => {
    const diretos = arquivos.filter((f) =>
      /from ['"]@radix-ui\/react-(alert-)?dialog['"]/.test(fs.readFileSync(path.join(SRC, f), 'utf8')),
    );
    expect(diretos.sort()).toEqual(Object.keys(RADIX_DIRETO).sort());
  });
}, 120_000);
