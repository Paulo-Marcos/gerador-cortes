// D-611: a central de shorts prontos — tudo o que falta subir, de qualquer corte.
//
// ## O problema que ela resolve
//
// A prateleira do Fire (D-581) organiza o despacho POR CORTE. Funciona para o
// corte que acabou de sair, e vira labirinto no dia de publicar: entrar num
// corte, pôr capa, sair, entrar no outro, pôr post, voltar ao primeiro porque
// faltou o TikTok. O operador não pensa "o que falta do corte 7", pensa "o que
// ainda não foi". Esta tela responde essa pergunta de uma vez.
//
// ## Quando um short sai daqui
//
// Só quando está no ar nas TRÊS redes (ou quando o corte foi declarado
// finalizado, D-593). Sair na primeira publicação esconderia exatamente o que
// mais se esquece: o Instagram que ficou para depois.
//
// ## O que se faz aqui, e o que não
//
// Post, capa, kit de textos e lote — o FECHO. Editar o trecho (bordas, palco,
// gancho) continua na tela de edição: um short que precisa de ajuste de corte
// não está pronto, e trazer o editor para cá devolveria à central a poluição
// que a D-581 tirou da edição.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { mensagemErro } from '@/lib/mensagemErro';
import { umDe, useParametrosDaUrl } from '@/shared/url/useParametrosDaUrl';
import { cn } from '@/lib/utils';
import { useDefinirChrome } from '@/upgrade/UpgradeChrome';
import { MolduraDeVideo } from '@/upgrade/MolduraDeVideo';
import {
  REDES_DO_SHORT,
  contarPorFiltro,
  filtrarProntos,
  origemDoPronto,
  paraOLote,
  publicacoesDosProntos,
  redesQueFaltam,
  type FiltroDosProntos,
} from './centralProntos';
import { FaixaDaConferencia } from './FaixaDaConferencia';
import { KitDoShortModal } from './KitDoShortModal';
import { PublicarEmLoteModal } from './PublicarEmLoteModal';
import { ConferirAntesDePublicar } from './AvisoDoTrecho';
import { alternar } from './selecaoDoLote';
import { capaImagemUrl, shortVideoUrl, type ShortPronto } from './shortsApi';
import { useFechoDoShort } from './useFechoDoShort';
import { GerarCapaComIA } from './AcoesRapidasDoShort';
import { FaltaOTexto } from './FaltaOTexto';
import { useLoteAtual } from './useLotePublicacao';
import { PRONTOS_KEY, useShortsProntos } from './useShortsProntos';
import { Icon, ICONE_DO_CONCEITO } from '@/upgrade/Icon';

const FILTROS: Array<{ id: FiltroDosProntos; texto: string }> = [
  { id: 'todos', texto: 'Todos' },
  ...REDES_DO_SHORT.map((r) => ({ id: r.id, texto: `Falta ${r.rotulo}` })),
  { id: 'sem_post', texto: 'Sem post' },
  { id: 'sem_capa', texto: 'Sem capa' },
];

const IDS_DOS_FILTROS = FILTROS.map((f) => f.id);

/** D-1237 (§8.2): o chip mora em `?filtro=`; sem ele, ou com um que não existe, é "Todos". */
function useFiltroNaUrl() {
  const [parametros, gravar] = useParametrosDaUrl();
  const filtro = umDe(parametros.get('filtro'), IDS_DOS_FILTROS, 'todos');
  const filtrar = (id: FiltroDosProntos) => gravar({ filtro: id === 'todos' ? null : id });
  return [filtro, filtrar] as const;
}

/** D-1204: sem resposta, "0 shorts faltando" seria dizer que está tudo no ar. */
function resumoDosProntos(
  semResposta: boolean,
  total: number,
  contagens: { sem_post: number; sem_capa: number },
) {
  if (semResposta) return 'sem a lista de prontos';
  return [
    `${total} short${total === 1 ? '' : 's'} faltando em alguma rede`,
    contagens.sem_post > 0 ? `${contagens.sem_post} sem post` : null,
    contagens.sem_capa > 0 ? `${contagens.sem_capa} sem capa` : null,
  ]
    .filter(Boolean)
    .join(' · ');
}

function FalhaDosProntos({ erro, aoTentar }: { erro: unknown; aoTentar: () => void }) {
  return (
    <EstadoDeErro
      titulo="Não consegui carregar os shorts prontos"
      motivo={mensagemErro(erro, 'O backend não respondeu. Tente de novo.')}
      aoTentar={aoTentar}
    />
  );
}

export default function ShortsProntosPage() {
  const { data, isLoading, isError, error, refetch } = useShortsProntos();
  const [filtro, setFiltro] = useFiltroNaUrl();
  const [selecionados, setSelecionados] = useState<string[]>([]);
  // Cada abertura do lote é um modal novo (via `key`): ele nasce com a seleção
  // DESTA tela, e não com a que sobrou da última vez.
  const [aberturaDoLote, setAberturaDoLote] = useState(0);
  const [publicandoEmLote, setPublicandoEmLote] = useState(false);

  const prontos = useMemo(() => data?.shorts ?? [], [data]);
  const visiveis = useMemo(() => filtrarProntos(prontos, filtro), [prontos, filtro]);
  const contagens = useMemo(() => contarPorFiltro(prontos), [prontos]);
  const registradas = useMemo(() => publicacoesDosProntos(prontos), [prontos]);
  const doLote = useMemo(() => paraOLote(prontos), [prontos]);

  // Selecionado que sumiu da central (subiu em tudo) não pode ir para o lote.
  const escolhidos = selecionados.filter((id) => prontos.some((p) => p.id === id));
  // Sem nada marcado, o botão publica o que está À VISTA — é o "subir todos".
  const alvoDoLote = escolhidos.length > 0 ? escolhidos : visiveis.map((p) => p.id);
  const todosVisiveisMarcados =
    visiveis.length > 0 && visiveis.every((p) => escolhidos.includes(p.id));

  useAtualizarAoPublicar();

  const abrirLote = () => {
    setAberturaDoLote((n) => n + 1);
    setPublicandoEmLote(true);
  };
  const textoDoPrimario =
    alvoDoLote.length === 0
      ? 'Nada para publicar'
      : escolhidos.length > 0
        ? `Publicar ${escolhidos.length} selecionado${escolhidos.length === 1 ? '' : 's'}`
        : `Publicar todos (${alvoDoLote.length})`;
  const resumo = resumoDosProntos(isError && !data, prontos.length, contagens);

  useDefinirChrome(
    {
      titulo: 'Prontos para publicar',
      sub: resumo,
      barra: {
        primario: {
          texto: textoDoPrimario,
          icone: ICONE_DO_CONCEITO.publicar,
          onClick: abrirLote,
          desabilitado: alvoDoLote.length === 0,
        },
      },
    },
    [resumo, textoDoPrimario, alvoDoLote.length],
  );

  return (
    <div
      className={cn(
        'flex min-h-0 flex-col overflow-hidden text-fg',
        '',
        '',
      )}
    >

      <div className="">
        {prontos.length > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-1.5">
            {FILTROS.map((f) => (
              <button
                key={f.id}
                type="button"
                aria-pressed={filtro === f.id}
                onClick={() => setFiltro(f.id)}
                className={cn(
                  'rounded-full border px-2.5 py-1 text-micro transition-colors',
                  filtro === f.id
                    ? 'border-iris bg-iris-suave font-semibold'
                    : 'border-fio-2 text-fg-3 hover:bg-poco',
                )}
              >
                {f.texto} <span className="font-code tabular-nums">{contagens[f.id]}</span>
              </button>
            ))}
            <div className="flex-1" />
            {visiveis.length > 0 && (
              <button
                type="button"
                className="text-micro text-iris"
                onClick={() =>
                  setSelecionados(todosVisiveisMarcados ? [] : visiveis.map((p) => p.id))
                }
              >
                {todosVisiveisMarcados ? 'limpar seleção' : 'selecionar todos'}
              </button>
            )}
          </div>
        )}

        {isLoading && (
          <p className="py-16 text-center text-corpo text-fg-2">
            Juntando os shorts prontos…
          </p>
        )}

        {isError && (
          <FalhaDosProntos erro={error} aoTentar={() => void refetch()} />
        )}

        {!isLoading && !isError && prontos.length === 0 && (
          <div className="mx-auto max-w-md py-16 text-center">
            <Icon name="layout-grid" ilustracao={28} className="mx-auto text-fg-2" />
            <p className="mt-3 text-linha font-semibold">Nada esperando publicação</p>
            <p className="mt-2 text-corpo leading-relaxed text-fg-2">
              Nenhum short renderizado está faltando no YouTube, no TikTok ou no Instagram. Os
              próximos que você renderizar na fábrica aparecem aqui.
            </p>
            <Button variant="secundario" size="pq" className="mt-3" asChild>
              <Link to="/shorts">Ir para os Shorts</Link>
            </Button>
          </div>
        )}

        <FaixaDaConferencia prontos={visiveis} />
        {visiveis.length > 0 && (
          // D-1203: o cartão com o vídeo 9:16 mede de 724 a 764 px conforme a largura da coluna;
          // sem padding, o miolo é isso menos os 2 px de borda.
          <div className="cc-lista-longa grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-3 [--altura-do-item:840px]">
            {visiveis.map((pronto) => (
              <CartaoDaCentral
                key={pronto.id}
                pronto={pronto}
                marcado={escolhidos.includes(pronto.id)}
                onMarcar={() => setSelecionados((atual) => alternar(atual, pronto.id))}
              />
            ))}
          </div>
        )}

        {prontos.length > 0 && visiveis.length === 0 && (
          <p className="py-10 text-center text-corpo text-fg-2">
            Nenhum short neste filtro.
          </p>
        )}
      </div>

      <PublicarEmLoteModal
        key={aberturaDoLote}
        open={publicandoEmLote}
        onClose={() => setPublicandoEmLote(false)}
        shorts={doLote}
        publicacoes={registradas}
        selecaoInicial={alvoDoLote}
        plataformasIniciais={redesQueFaltam(prontos, alvoDoLote)}
      />
    </div>
  );
}

/**
 * Refaz a central a cada publicação que o lote conclui.
 *
 * Esperar o lote inteiro terminar deixaria na tela, por minutos, shorts que já
 * subiram em tudo — e o operador marcaria de novo o que acabou de publicar.
 */
function useAtualizarAoPublicar() {
  const cliente = useQueryClient();
  const lote = useLoteAtual().data?.lote ?? null;
  const publicados = lote
    ? lote.raias.flatMap((r) => r.itens).filter((i) => i.estado === 'publicado').length
    : 0;
  const anterior = useRef(publicados);

  useEffect(() => {
    if (publicados === anterior.current) return;
    anterior.current = publicados;
    void cliente.invalidateQueries({ queryKey: PRONTOS_KEY });
  }, [publicados, cliente]);
}

function CartaoDaCentral({
  pronto,
  marcado,
  onMarcar,
}: {
  pronto: ShortPronto;
  marcado: boolean;
  onMarcar: () => void;
}) {
  const fecho = useFechoDoShort(pronto);
  const [kitAberto, setKitAberto] = useState(false);
  const cliente = useQueryClient();
  const relerProntos = useCallback(() => void cliente.invalidateQueries({ queryKey: PRONTOS_KEY }), [cliente]);

  // O cartão resume post e capa a partir da central; quando um dos modais
  // fecha, o resumo pode ter mudado — "sem capa" logo depois de escolher a
  // capa faria parecer que a escolha não gravou.
  const etapaAnterior = useRef(fecho.etapa);
  useEffect(() => {
    if (etapaAnterior.current !== 'nenhuma' && fecho.etapa === 'nenhuma') relerProntos();
    etapaAnterior.current = fecho.etapa;
  }, [fecho.etapa, relerProntos]);

  return (
    <article
      className={cn(
        'flex flex-col overflow-hidden rounded-cartao border bg-painel-solido',
        marcado ? 'border-iris' : 'border-fio-2',
      )}
    >
      {/* R4: a moldura de vídeo também no retrato. `mat` maior que o do 16:9
          porque no vertical a moldura aparece nas laterais, que é onde a
          vertical tem mais borda por área. */}
      <MolduraDeVideo proporcao="9/16" mat={9}>
        <video
          src={shortVideoUrl(pronto.id, 'final')}
          controls
          preload="metadata"
          poster={
            pronto.capa.tem_capa ? capaImagemUrl(pronto.id, pronto.capa.instante_seg) : undefined
          }
          className="absolute inset-0 h-full w-full"
        />
        <label
          className="absolute left-2 top-2 flex cursor-pointer items-center gap-1 rounded-etiqueta bg-black/60 px-1.5 py-1 text-micro text-white"
          title="Incluir no lote"
        >
          <input name="selecionados" type="checkbox"
            checked={marcado}
            onChange={onMarcar}
            className="size-3.5 accent-iris"
          />
          lote
        </label>
      </MolduraDeVideo>

      <div className="flex flex-col gap-2 p-2.5">
        <div>
          <h3 className="line-clamp-2 text-pequeno font-bold leading-snug" title={pronto.titulo}>
            {pronto.titulo || `Trecho ${pronto.numero}`}
          </h3>
          <Link
            to={`/shorts/${pronto.corte_id}/workspace`}
            className="block truncate text-micro text-fg-2 hover:text-iris"
            title={pronto.corte_titulo}
          >
            {origemDoPronto(pronto)} · {Math.round(pronto.duracao_seg)}s
          </Link>
        </div>

        {/* Onde já está e onde falta — as três redes sempre, na mesma ordem,
            para a leitura de uma grade inteira ser por coluna e não por texto. */}
        <div className="flex flex-wrap gap-1">
          {REDES_DO_SHORT.map((rede) => {
            const noAr = pronto.publicadas.includes(rede.id);
            return (
              <span
                key={rede.id}
                className={cn(
                  'inline-flex items-center gap-0.5 rounded-etiqueta px-1.5 py-0.5 font-code text-micro',
                  noAr
                    ? 'bg-ok/13 text-ok'
                    : 'bg-poco text-fg-2',
                )}
                title={noAr ? `já está no ${rede.rotulo}` : `falta no ${rede.rotulo}`}
              >
                {noAr ? <Icon name="check" /> : <Icon name="circle-dashed" />}
                {rede.rotulo}
              </span>
            );
          })}
        </div>

        <ConferirAntesDePublicar short={pronto} />
        <BotaoDoFecho
          icone={<Icon name="file-text" />}
          titulo={pronto.post.gerado ? pronto.post.titulo : 'Escrever o post'}
          nota={pronto.post.gerado ? `${pronto.post.hashtags} hashtags` : 'sem post ainda'}
          falta={!pronto.post.gerado}
          onClick={fecho.abrirPost}
        />
        <FaltaOTexto shortId={pronto.id} renderizado />
        <BotaoDoFecho
          icone={<Icon name="image" />}
          titulo={pronto.capa.tem_capa ? 'Capa escolhida' : 'Escolher a capa'}
          nota={pronto.capa.tem_capa ? 'trocar a capa' : 'sem capa: pede confirmação'}
          falta={!pronto.capa.tem_capa}
          onClick={fecho.abrirCapa}
        />
        <GerarCapaComIA shortId={pronto.id} aoConcluir={relerProntos} onEscreverTitulo={fecho.abrirPost} />
        <Button variant="secundario" size="pq" onClick={() => setKitAberto(true)}>
          <Icon name="clipboard-list" />
          Kit de publicação
        </Button>
      </div>

      {fecho.modais}
      <KitDoShortModal open={kitAberto} onClose={() => setKitAberto(false)} short={pronto} />
    </article>
  );
}

function BotaoDoFecho({
  icone,
  titulo,
  nota,
  falta,
  onClick,
}: {
  icone: React.ReactNode;
  titulo: string;
  nota: string;
  falta: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'flex items-center gap-2 rounded-ladrilho border px-2.5 py-1.5 text-left transition-colors hover:bg-poco',
        falta ? 'border-dashed border-fio-2' : 'border-fio',
      )}
    >
      <span className={cn('flex-none', falta ? 'text-iris' : 'opacity-70')}>{icone}</span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-pequeno font-semibold">{titulo}</span>
        <span className="block truncate text-micro text-fg-2">{nota}</span>
      </span>
    </button>
  );
}
