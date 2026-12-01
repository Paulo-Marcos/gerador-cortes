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

const SALVA_AO_SAIR = 'grava ao sair do campo, e a caixa tira o foco dele antes de fechar (D-1208)';
const GRAVA_NA_ESCOLHA = 'grava no próprio gesto: não há rascunho';
const PALCO_DO_ESTILO =
  'nesta caixa o palco do estilo do corte grava ao fechar (useGravarAoFechar, D-1205); no preset, quem declara é o RodapeDoPreset';
const FICA_GUARDADO = 'o intervalo e o JSON colado ficam nesta caixa fechada e voltam ao reabrir (D-746)';

/**
 * D-1255: `arquivo::dono` → `arquivo <campo>` → por que, NESTA caixa, o campo não precisa
 * de declaração no caminho. O motivo depende de quem desenha: o mesmo campo noutra caixa
 * reprova. E a declaração de um vizinho não o cobre.
 */
const CAMPO_SEM_DECLARACAO: Record<string, Record<string, string>> = {
  'features/metadata/MetadataModal.tsx::MetadataModal': {
    'features/metadata/TextosDoCorte.tsx <Input name="titulo_youtube">': SALVA_AO_SAIR,
    'features/metadata/TextosDoCorte.tsx <Textarea name="descricao_youtube">': SALVA_AO_SAIR,
    'features/metadata/TextosDoCorte.tsx <Textarea name="tags_youtube">': SALVA_AO_SAIR,
    'features/metadata/TextosDoCorte.tsx <Textarea name="texto_capa">': SALVA_AO_SAIR,
    'features/metadata/CapaTikTokSlot.tsx <input name="arquivo">': GRAVA_NA_ESCOLHA,
    'features/metadata/CapaYoutubeDoModal.tsx <input name="file">': GRAVA_NA_ESCOLHA,
  },
  'features/shorts/CapaModal.tsx::CapaModal': {
    'features/shorts/CapaModal.tsx <input name="arquivo">': GRAVA_NA_ESCOLHA,
  },
  'features/projeto-detalhe/AnaliseIaModal.tsx::AnaliseIaModalDaLive': {
    'components/PromptManualPanel.tsx <textarea name="resposta">': FICA_GUARDADO,
    'features/projeto-detalhe/AnaliseIaModal.tsx <Input name="blocos">': FICA_GUARDADO,
    'features/projeto-detalhe/AnaliseIaModal.tsx <Input name="fim_hms">': FICA_GUARDADO,
    'features/projeto-detalhe/AnaliseIaModal.tsx <Input name="inicio_hms">': FICA_GUARDADO,
  },
  'features/shorts/DefinirPalcoModal.tsx::DefinirPalcoModal': {
    'features/shorts/DefinirPalcoModal.tsx <select name="moldura">': GRAVA_NA_ESCOLHA,
    'features/shorts/DefinirPalcoModal.tsx <select name="palco_preset">': GRAVA_NA_ESCOLHA,
    'features/shorts/PalcoDoCorte.tsx <select name="preset">': GRAVA_NA_ESCOLHA,
    'features/shorts/EditorDePalco.tsx <input name={lado}>': SALVA_AO_SAIR,
    'features/channels/CardsDoCanal.tsx <input name="ocultos">': PALCO_DO_ESTILO,
    'features/channels/ControlesDoPalco.tsx <Input name={campo}>': PALCO_DO_ESTILO,
    'features/channels/ControlesDoPalco.tsx <input name="automatica">': PALCO_DO_ESTILO,
    'features/channels/PalcoComponentesSection.tsx <input name={item.chave}>': PALCO_DO_ESTILO,
    'features/channels/PalcoDoTipoNoModal.tsx <Input name="handle">': PALCO_DO_ESTILO,
    'features/channels/PalcoDoTipoNoModal.tsx <Input name="nome">': PALCO_DO_ESTILO,
    'features/channels/PalcoDoTipoNoModal.tsx <input name="cabecalhoAtivo">': PALCO_DO_ESTILO,
    'features/channels/PalcoDoTipoNoModal.tsx <input name="placaAtiva">': PALCO_DO_ESTILO,
  },
};

/** `arquivo::dono` → de onde vem o miolo repassado, e quem responde por ele. */
const REPASSA_MIOLO: Record<string, string> = {
  'features/shorts/DefinirPalcoModal.tsx::DefinirPalcoModal':
    'o rodapé do preset vem do PresetDoPalcoModal, que declara no RodapeDoPreset (testes da D-1208)',
  'upgrade/GavetaDaFila.tsx::GavetaDaFila': 'conteúdo de vitrine e teste; o app abre a gaveta sem filho e sem campo',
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
/** O que a caixa calada deixa sem pergunta. Na própria, a declaração não conta: tudo. */
const semPergunta = (d: DialogoLido) => {
  if (pergunta(d)) return [];
  return d.proprio ? d.campos : d.descobertos.filter((c) => !CAMPO_SEM_DECLARACAO[chave(d)]?.[c]);
};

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

  it('o literal `false` não declara, nem na caixa nem no gancho (D-1255)', () => {
    const naCaixa = ler({ 'tela.tsx': `export function T() { return <Dialog pendente={false}><input /></Dialog>; }` });
    expect(naCaixa[0].declara).toBe(false);
    const noMiolo = tela('<Corpo />');
    noMiolo['forms/Nome.tsx'] = `export function Nome() { useAlteracaoPendente(false); return <input />; }`;
    expect(ler(noMiolo)[0].declara).toBe(false);
  });

  it('o gancho que o dono chama por um hook de outro arquivo não conta (D-1255)', () => {
    const hook = `export function useNome() { useAlteracaoPendente(true); return { campo: <input name="n" /> }; }`;
    const peloDono = ler({
      'tela.tsx': `import { useNome } from './useNome';
        export function T() { const form = useNome(); return <Modal>{form.campo}</Modal>; }`,
      'useNome.tsx': hook,
    })[0];
    expect(peloDono.campos).toEqual(['useNome.tsx <input name="n">']);
    expect(peloDono.declara).toBe(false);

    const peloMiolo = ler({
      'tela.tsx': `import { useNome } from './useNome';
        export function T() { return <Modal><Corpo /></Modal>; }
        function Corpo() { return useNome().campo; }`,
      'useNome.tsx': hook,
    })[0];
    expect(peloMiolo.declara).toBe(true);
  });

  it('a caixa renomeada no import continua sendo caixa (D-1255)', () => {
    const caixas = ler({
      'tela.tsx': `import { Modal as Caixa } from '@/components/ui/modal';
        import { useAlteracaoPendente as usePendencia } from '@/components/ui/dialog';
        export function T() { return <Caixa><Corpo /></Caixa>; }
        function Corpo() { usePendencia(x); return <input name="a" />; }
        export function U() { return <Caixa><input name="b" /></Caixa>; }`,
    });
    expect(caixas.map((d) => [d.dono, d.declara])).toEqual([
      ['T', true],
      ['U', false],
    ]);
  });

  it.each([
    ['prop aninhada', `{ r }: { r?: { rodape: React.ReactNode } }`, '{r?.rodape}'],
    ['interface do arquivo', 'props: Props', '{props.rodape}'],
    ['função que desenha', `{ rodape }: { rodape: () => React.ReactNode }`, '{rodape()}'],
    ['nome local trocado', `{ rodape: pe }: Props`, '{aberto && pe}'],
    ['entregue ao rodapé da caixa', `{ rodape }: Props`, '<Dentro pe={rodape} />'],
  ])('JSX que chega por outra prop é miolo de quem chama: %s (D-1255)', (_, parametro, miolo) => {
    const [d] = ler({
      'tela.tsx': `interface Props { rodape: React.ReactNode }
        export function T(${parametro}) { return <Modal>${miolo}</Modal>; }`,
    });
    expect(d.repassaFilhos).toBe(true);
  });

  it('prop de texto desenhada na caixa não é repasse (D-1255)', () => {
    const [d] = ler({
      'tela.tsx': `interface Props { nome: string; rodape: React.ReactNode }
        export function T({ nome, rodape }: Props) { return <Modal>{rodape ? nome : null}</Modal>; }`,
    });
    expect(d.repassaFilhos).toBe(false);
  });

  it('a declaração cobre quem a chama e o que ele desenha, não o vizinho (D-1255)', () => {
    const caixa = (miolo: string, atributo = '') =>
      ler({
        'tela.tsx': `export function T() { return <Modal ${atributo}>${miolo}</Modal>; }
          function Nome() { useAlteracaoPendente(x); return <><input name="nome" /><Mais /></>; }
          function Mais() { return <input name="mais" />; }
          function Vizinho() { return <input name="vizinho" />; }`,
      })[0];
    expect(caixa('<Nome />')).toMatchObject({ declara: true, descobertos: [] });
    expect(caixa('<><Nome /><Vizinho /></>')).toMatchObject({
      declara: false,
      descobertos: ['tela.tsx <input name="vizinho">'],
    });
    // O mesmo componente por um caminho coberto e por outro nu: o nu manda.
    expect(caixa('<><Nome /><Mais /></>').descobertos).toEqual(['tela.tsx <input name="mais">']);
    expect(caixa('<><Nome /><input name="solto" /></>').descobertos).toEqual(['tela.tsx <input name="solto">']);
    expect(caixa('<><Nome /><Vizinho /></>', 'pendente={x}')).toMatchObject({ declara: true, descobertos: [] });
  });

  it('a isenção de um campo vale só na caixa listada (D-1255)', () => {
    const arquivo = 'features/shorts/CapaModal.tsx';
    const desenhada = (dono: string) =>
      criarLeitorDeDialogos((a) =>
        a === arquivo ? `export function ${dono}() { return <Modal><input name="arquivo" /></Modal>; }` : null,
      )(arquivo)[0];
    expect(semPergunta(desenhada('CapaModal'))).toEqual([]);
    expect(semPergunta(desenhada('CaixaNova'))).toEqual([`${arquivo} <input name="arquivo">`]);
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
      .filter((d) => semPergunta(d).length > 0 && !(chave(d) in SEM_PENDENCIA))
      .map((d) => `${chave(d)} → ${semPergunta(d).join(', ')}`);
    expect(calados).toEqual([]);
  });

  it('a lista de isentos só tem quem ainda precisa dela', () => {
    const calados = new Set(comCampo.filter((d) => !pergunta(d)).map(chave));
    expect(Object.keys(SEM_PENDENCIA).filter((c) => !calados.has(c))).toEqual([]);
    const nus = new Set(
      comCampo
        .filter((d) => !d.proprio && !pergunta(d))
        .flatMap((d) => d.descobertos.map((c) => `${chave(d)} → ${c}`)),
    );
    const isentos = Object.entries(CAMPO_SEM_DECLARACAO).flatMap(([caixa, campos]) =>
      Object.keys(campos).map((c) => `${caixa} → ${c}`),
    );
    expect(isentos.filter((i) => !nus.has(i))).toEqual([]);
  });

  it('caixa que passa o miolo adiante teria o campo em quem chama: só as da lista', () => {
    const repassam = dialogos.filter((d) => d.repassaFilhos).map(chave);
    expect(repassam.sort()).toEqual(Object.keys(REPASSA_MIOLO).sort());
  });

  it('ninguém abre um Dialog do Radix por fora do Dialog do app sem estar na lista', () => {
    const diretos = arquivos.filter((f) =>
      /from ['"]@radix-ui\/react-(alert-)?dialog['"]/.test(fs.readFileSync(path.join(SRC, f), 'utf8')),
    );
    expect(diretos.sort()).toEqual(Object.keys(RADIX_DIRETO).sort());
  });
}, 120_000);
