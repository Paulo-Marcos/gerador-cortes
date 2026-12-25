import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ReadingModal } from '@/features/editor/CommonTopBar';
import type { ReadingPatch } from '@/lib/readingMetadata';
import { SeloDaOrigem } from '@/features/projeto-detalhe/SeloDaOrigem';
import { useProjeto } from '@/features/projeto-detalhe/useProjetoDetalhe';
import { resolveThumbUrl } from '@/lib/api';
import { estaAprovado, passouPelaRevisao } from '@/lib/statusDoCorte';
import { thumbnailUrl } from '@/lib/utils';
import type { Corte, StatusExportCorte } from '@/types/models';
import { COR_DO_SELO, TOM_DO_CORTE } from '@/upgrade/SeloDeEstado';
import { montarTira } from '@/upgrade/tiraDoCorte';
import { acoesDoEditor } from './acoesDoEditor';
import { MetadadosDoCorteModal, statusMinimo } from '@/features/metadata/MetadadosDoCorteModal';
import {
  useDefinirChrome,
  type ChromeBarra,
  type ChromeEstado,
  type ItemDeLista,
} from '@/upgrade/UpgradeChrome';
import { PorQueNaBancada } from '@/features/porque-do-corte/PorQueNaBancada';
import { PendenciasDoCorte } from './PendenciasDoCorte';
import { acharCorteVizinho, separarRiscados } from './riscarCorte';
import { RiscadosDaLista } from './RiscadosDaLista';

// ─────────────────────────────────────────────────────────────────
// D-599 Etapa 4 · a Bancada conversa com a casca.
//
// Este componente não desenha nada: ele traduz o estado do editor para
// o vocabulário da casca. Existe separado porque a alternativa era
// espalhar quarenta linhas de `useDefinirChrome` dentro de um arquivo de
// 1357 linhas que está travado — e porque a tradução é a parte que a
// Pós-produção e a Revisão final vão reaproveitar sem mudar uma vírgula
// do editor.
//
// RODADA 2 · a lista é declarada UMA vez.
//
// Antes eram duas: `contexto.itens` (coluna) e `seletor.itens` (painel),
// com legendas de formato diferente e títulos que já discordavam —
// "Cortes da live" na coluna, "Cortes de LIVE 267" no painel. Agora é
// `lista` + `atual`, e a casca escolhe onde pintar. Saíram ~30 linhas.
//
// Saiu também o lembrete de J/K: a casca o injeta sempre que existe
// `atual`, então declarar aqui era escrevê-lo duas vezes (e mantinha
// morto o caminho da injeção).
// ─────────────────────────────────────────────────────────────────

export type BancadaChromeProps = {
  projetoId: string;
  tituloLive: string;
  cortes: Corte[];
  corte: Corte;
  exportStatus: StatusExportCorte[];
  /** Caminho de cada corte na tela atual: trocar de corte não troca de tela. */
  caminhoDoCorte: (corte: Corte) => string;
  /** Rótulo da fase, para o subtítulo: "bruto 18:32 · trecho 46s". */
  sub: string;
  fire: boolean;
  sujo: boolean;
  salvando: boolean;
  brutoPronto: boolean;
  brutoOcupado: boolean;
  /** Miniatura da live, quando a tela a tem (`thumbnailUrl`). Sem ela a
   *  caixa não é desenhada — cinza vazio não identifica nada. */
  thumbLive?: string;
  /** Miniatura por corte, quando existir. */
  thumbDoCorte?: (corte: Corte) => string | undefined;
  /** Sem ele a barra não mostra Salvar (a Pós não tem o que salvar). */
  onSalvar?: () => void;
  /** Sem ele o topo não oferece "Gerar/Regerar bruto" (a Revisão não gera). */
  onGerarBruto?: () => void;
  onToggleFire: () => void;
  fireOcupado?: boolean;
  /** D-610: Leitura como qualificador da barra. Sem isto o botão não aparece
   *  (Pós e Revisão não o usam). */
  leitura?: {
    ativo: boolean;
    autor: string;
    parte: number;
    ocupado?: boolean;
    onAlternar: () => void;
    onAtualizar: (patch: ReadingPatch) => void;
  };
  onAprovar: () => void;
  /** D-1088: riscar o corte (R), sem diálogo. Sem ele a barra não o mostra.
   *  `bloqueio` apaga o botão e diz por quê (corte já no YouTube).
   *  D-1092: é também o que liga a seção Riscados com o "Trazer de volta": riscar
   *  e trazer de volta são curadoria, só da etapa Cortes. Na Pós e na Revisão o
   *  riscado só some da lista e do J/K. */
  riscar?: { onRiscar: () => void; bloqueio?: string | null };
  onNovoTrecho?: () => void;
  /** D-746: a tela troca peças da barra padrão. A Pós e o editor usam para dizer
   *  a verdade: primário com o próximo passo, veredito à parte.
   *  Chave presente com `undefined` REMOVE a peça. */
  barra?: Partial<ChromeBarra>;
  /** D-1150 (§7.3): o editor troca de corte pelo mapa do cabeçalho, e a lista lateral
   *  "Cortes da live" sai. A Pós e a Revisão seguem com a lista. O J/K não muda: vem do
   *  `atual`, que continua declarado. */
  semLista?: boolean;
};

// A capa que a tela der; sem ela, a do export, quando já existe.
function capaDoCorteOuExport(
  c: Corte,
  projetoId: string,
  exportStatus: StatusExportCorte[],
  thumbDoCorte?: (c: Corte) => string | undefined,
) {
  return (
    thumbDoCorte?.(c) ??
    resolveThumbUrl(projetoId, exportStatus.find((s) => s.corte_id === c.id)?.thumbnail_path) ??
    undefined
  );
}

const TECLAS_DA_BANCADA = [{ teclas: ['Space'], texto: 'tocar' }, { teclas: ['W'], texto: 'por quê' }];
/** D-1150: sem a lista, a casca não injeta o lembrete do J/K (ele vem com o seletor);
 *  o editor, que troca de corte pelo mapa e pelo J/K, o declara. */
const TROCAR_DE_CORTE = { teclas: ['J', 'K'], texto: 'trocar de corte' };

/** O que as três telas de um corte levam à barra: o porquê dele e o que ficou em aberto. */
function partesDoCorteNaBarra(corte: Corte) {
  return {
    extra: <PorQueNaBancada corte={corte} />,
    pendencias: <PendenciasDoCorte corte={corte} />,
  };
}

export function BancadaChrome({
  projetoId,
  tituloLive,
  cortes,
  corte,
  exportStatus,
  caminhoDoCorte,
  sub,
  fire,
  sujo,
  salvando,
  brutoPronto,
  brutoOcupado,
  thumbLive,
  thumbDoCorte,
  onSalvar,
  onGerarBruto,
  onToggleFire,
  fireOcupado,
  leitura,
  onAprovar,
  riscar,
  onNovoTrecho,
  barra,
  semLista = false,
}: BancadaChromeProps) {
  const navigate = useNavigate();
  const [editandoLeitura, setEditandoLeitura] = useState(false);
  const [metaDoCorte, setMetaDoCorte] = useState<Corte | null>(null);
  const statusDe = (c: Corte) => exportStatus.find((s) => s.corte_id === c.id);

  // D-1092: o riscado sai da lista e do J/K; na etapa Cortes fica na seção do fim.
  const { vivos, riscados } = separarRiscados(cortes);
  const irPara = (delta: -1 | 1) =>
    navigate(caminhoDoCorte(acharCorteVizinho(cortes, corte.id, delta) ?? corte));

  // Miniaturas reais por padrão, sem cada tela repetir a conta: a da live vem
  // do projeto (mesma query que as telas já fizeram, em cache) e a do corte é
  // a capa do export, quando já existe. Sem capa, a caixa não é desenhada.
  const projeto = useProjeto(projetoId);
  const prontos = exportStatus.filter((s) => passouPelaRevisao(s, Boolean(projeto.data?.arquivos_limpos))).length;

  const capaDaLive =
    thumbLive ?? thumbnailUrl(projeto.data?.youtube_url ?? '', 'mq') ?? undefined;
  const capaDoCorte = (c: Corte) =>
    capaDoCorteOuExport(c, projetoId, exportStatus, thumbDoCorte);

  const itens: ItemDeLista[] = vivos.map((c) => ({
    id: c.id,
    num: String(c.numero),
    titulo: c.titulo_proposto,
    legenda: `#${c.numero} · ${c.inicio_hms} → ${c.fim_hms}`,
    selo: <SeloDaOrigem origem={c.origem_analise} />,
    thumb: capaDoCorte(c),
    // R4: o ponto de estado vem do vocabulário do selo — a cópia local aqui
    // ainda pintava "aprovado" com a tinta dos botões (--accent2).
    dot: COR_DO_SELO[TOM_DO_CORTE[c.status] ?? 'inerte'].cor,
    ativo: c.id === corte.id,
    onClick: () => navigate(caminhoDoCorte(c)),
    // D-746: a lista volta a dizer onde cada corte parou (a casca antiga
    // dizia) e abre o metadado de qualquer um sem trocar de tela.
    tira: statusDe(c) ? montarTira(statusDe(c)!, c.status) : undefined,
    acao: {
      icone: 'tags' as const,
      titulo: `Metadados do corte #${c.numero} — editar aqui, sem sair da tela`,
      onClick: () => setMetaDoCorte(c),
    },
  }));

  useDefinirChrome(
    {
      denso: true,
      titulo: `Corte #${corte.numero} — ${corte.titulo_proposto}`,
      sub,
      rotulos: [tituloLive, `#${corte.numero}`],
      // D-610: Fire e Salvar desceram para a barra de ações. D-870: o que
      // sobrava no topo (gerar bruto) foi para o Mais.
      acoes: acoesDoEditor({ brutoPronto, brutoOcupado, onGerarBruto, onEditarMetadados: semLista ? () => setMetaDoCorte(corte) : undefined }),
      estado: estadoDoSalvar(salvando, sujo),
      lista: semLista ? undefined : {
        cabecalho: { titulo: tituloLive, sub: `${vivos.length} cortes · ${prontos} prontos`, thumb: capaDaLive },
        titulo: 'Cortes da live',
        resumo: `${vivos.length} · ${prontos} prontos`,
        itens,
        rodape: riscar ? <RiscadosDaLista projetoId={projetoId} riscados={riscados} /> : undefined,
        acao: onNovoTrecho ? { texto: 'Novo trecho', onClick: onNovoTrecho } : undefined,
      },
      atual: {
        num: String(corte.numero),
        titulo: corte.titulo_proposto,
        selo: <SeloDaOrigem origem={corte.origem_analise} />,
        onAnterior: () => irPara(-1),
        onProximo: () => irPara(1),
        onVerTodos: () => navigate(`/projetos/${projetoId}`),
      },
      barra: {
        teclas: semLista ? [TROCAR_DE_CORTE, ...TECLAS_DA_BANCADA] : TECLAS_DA_BANCADA,
        // D-886: a nota da IA e o porquê do corte, nas três telas de um corte.
        ...partesDoCorteNaBarra(corte),
        alternancias: [
          {
            texto: 'Fire',
            icone: 'flame',
            ativo: fire,
            cor: 'var(--cc-iris-2)',
            corSuave: 'var(--cc-iris-suave)',
            titulo: fire ? 'Tirar do Fire (F)' : 'Marcar como Fire (F)',
            ocupado: fireOcupado,
            onClick: onToggleFire,
          },
          ...(leitura
            ? [
                {
                  texto: 'Leitura',
                  icone: 'book-open' as const,
                  ativo: leitura.ativo,
                  cor: 'var(--cc-info)',
                  corSuave: 'color-mix(in srgb, var(--cc-info) 13%, transparent)',
                  titulo: leitura.ativo
                    ? 'Tirar a leitura (L)'
                    : 'Marcar como leitura (L) — pede autor e parte',
                  ocupado: leitura.ocupado,
                  // Ligar pede autor e parte: é o prefixo do título no YouTube
                  // ("Leitura - autor - PT.2 |"). Desligar é um clique só.
                  onClick: () => {
                    if (!leitura.ativo) setEditandoLeitura(true);
                    leitura.onAlternar();
                  },
                  editar: {
                    titulo: `Editar autor e parte (${leitura.autor || 'sem autor'} · PT.${leitura.parte || 1})`,
                    onClick: () => setEditandoLeitura(true),
                  },
                },
              ]
            : []),
        ],
        secundario: botaoDeRiscar(riscar),
        terciario: onSalvar
          ? {
              titulo: sujo ? 'Salvar (Ctrl+S) — há mudanças' : 'Salvar (Ctrl+S)',
              icone: salvando ? 'loader' : 'check',
              onClick: onSalvar,
            }
          : undefined,
        primario: {
          texto: estaAprovado(corte.status) ? 'Aprovado' : 'Aprovar corte',
          icone: 'check',
          onClick: onAprovar,
        },
        ...barra,
      },
    },
    [
      projetoId,
      tituloLive,
      cortes,
      corte,
      exportStatus,
      sub,
      fire,
      sujo,
      salvando,
      brutoPronto,
      brutoOcupado,
      capaDaLive,
      fireOcupado,
      leitura?.ativo,
      leitura?.ocupado,
      barra?.primario?.texto,
      barra?.primario?.desabilitado,
      barra?.primario?.motivo,
      barra?.veredito?.aprovado, barra?.veredito?.ocupado,
      riscar?.bloqueio, semLista,
    ],
  );

  // O diálogo abre ao LIGAR a leitura e pelo lápis ao lado dela.
  return (
    <>
      {leitura ? (
        <ReadingModal
          open={editandoLeitura}
          author={leitura.autor}
          part={leitura.parte}
          disabled={leitura.ocupado}
          onClose={() => setEditandoLeitura(false)}
          onSave={(patch) => {
            leitura.onAtualizar(patch);
            setEditandoLeitura(false);
          }}
        />
      ) : null}
      {/* R4: o ícone de etiqueta abre O MESMO modal em Cortes, na Pós e aqui.
          Antes eram dois desenhos com a mesma promessa — e só um dizia que é
          consulta. Editar continua a um clique, pelo rodapé do modal. */}
      {metaDoCorte ? (
        <MetadadosDoCorteModal
          projetoId={projetoId}
          status={statusDe(metaDoCorte) ?? statusMinimo(metaDoCorte)}
          statusCorte={metaDoCorte.status}
          corte={metaDoCorte}
          aoFechar={() => setMetaDoCorte(null)}
        />
      ) : null}
    </>
  );
}

/** D-1088: o "Riscar corte" da barra, ao lado do Aprovar. Sem diálogo: o
 *  riscado guarda a proposta e o trabalho. Apagado, diz por quê. */
function botaoDeRiscar(riscar: BancadaChromeProps['riscar']): ChromeBarra['secundario'] {
  if (!riscar) return undefined;
  return {
    texto: 'Riscar corte',
    icone: 'x',
    tecla: 'R',
    desabilitado: Boolean(riscar.bloqueio),
    titulo: riscar.bloqueio ?? 'Riscar corte (R): guarda a proposta e o trabalho, e solta a mídia',
    onClick: riscar.onRiscar,
  };
}

/** O chip de estado da barra superior é o que responde "perdi alguma coisa?"
 *  sem exigir olhar para o botão Salvar. */
function estadoDoSalvar(salvando: boolean, sujo: boolean): ChromeEstado {
  if (salvando)
    return { texto: 'salvando…', icone: 'loader', cor: 'var(--cc-info)', bg: 'color-mix(in srgb, var(--cc-info) 13%, transparent)' };
  if (sujo)
    return { texto: 'não salvo', icone: 'triangle-alert', cor: 'var(--cc-aviso)', bg: 'color-mix(in srgb, var(--cc-aviso) 13%, transparent)' };
  return { texto: 'salvo', icone: 'circle-check', cor: 'var(--cc-ok)', bg: 'color-mix(in srgb, var(--cc-ok) 13%, transparent)' };
}
