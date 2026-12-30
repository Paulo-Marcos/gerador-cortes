import { Button } from '@/components/ui/button';
import { Modal } from '@/components/ui/modal';
import { useIaDaEtapa } from '@/lib/iaPorEtapa';
import { cn } from '@/lib/utils';
import {
  cortePorPlataforma,
  hashtagsDoTexto,
  parteEscondida,
  parteVisivel, postMudou,
  recadoDoTitulo,
  TITULO_MAX,
  tomDoTitulo,
  type TomDoTitulo,
} from './postDoShort';
import { useEscrevendoPost } from './FaltaOTexto';
import { useCamposDoPost } from './useCamposDoPost';
import { useAtualizarPost, useGerarPost, usePostDoShort } from './useShortsDoCorte';
import { AcaoDeIa } from '@/components/ui/acao-de-ia';
import { SeloDeProvider } from '@/components/ui/selo-provider';
import { providerEmVoo } from '@/lib/providerIa';
import { useUltimaGeracao } from '@/features/ia';
import { mensagemErro } from '@/lib/mensagemErro';
import type { ShortIdentificado } from './shortsApi';

// D-565 (onda 3): o texto que acompanha o short no feed.
//
// ## Por que esta tela precisava existir
//
// A tabela `metadados_shorts` está no banco desde a D-452 e nunca foi
// preenchida. Até aqui a publicação montava o texto na hora, a partir de
// `titulo_sugerido` e `gancho` — dois campos que a skill de shorts escreve para
// a CURADORIA. Ou seja: o que ia para o feed tinha sido escrito para outro
// leitor (você, na triagem), e ninguém revisava antes de subir.
//
// ## O que a tela mostra e por quê
//
// O título é partido em DOIS pedaços: o que aparece antes do "mais" e o que
// some atrás dele. Um contador diria "62/100" — verdadeiro e inútil. O que
// decide a escrita é saber ONDE o texto é cortado, e isso se vê, não se conta.

const TONS: Record<TomDoTitulo, string> = {
  vazio: 'text-fg-2',
  cabe: 'text-ok',
  corta: 'text-aviso',
};

/** RN-91: "Trecho manual" é nome provisório: não vai ao ar nem para a capa. */
const SEM_TITULO_PARA_SAIR = 'Este short ainda não tem título: sem ele, não dá para publicar nem gerar a capa.';

interface Props {
  open: boolean;
  onClose: () => void;
  short: ShortIdentificado;
}

export function PostModal({ open, onClose, short }: Props) {
  const post = usePostDoShort(short.id, open);
  const gerar = useGerarPost(short.id);
  const salvar = useAtualizarPost(short.id);

  const { campos, mudar, aceitar } = useCamposDoPost(open, post.data);
  const { titulo, descricao, tags } = campos;

  // O render manda a IA escrever sozinho, no servidor (RN-91). Abrir o modal no meio disso
  // mostra "escrevendo…", e não campos vazios com um botão que dispararia outra escrita.
  const escrevendo = useEscrevendoPost(short.id, post.data);
  const iaDaEtapa = useIaDaEtapa('post_do_short'); // a de quem escreveu sem botão: o render
  const emVoo = providerEmVoo(gerar) ?? (escrevendo ? iaDaEtapa : null);
  // Quem escreveu o texto que está na tela: esta geração, ou a última registrada.
  const ultima = useUltimaGeracao('metadados-short-expert', { shortId: short.id }, open);
  const geradoPor = gerar.variables ?? ultima.data?.provider ?? null;

  const tom = tomDoTitulo(titulo);
  const hashtags = hashtagsDoTexto(tags);
  const ocupado = escrevendo || salvar.isPending;

  return (
    <Modal open={open} onClose={onClose} pendente={postMudou(post.data, campos)} title="Escrever o post deste short" size="2xl">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <AcaoDeIa
            rotulo={post.data?.gerado ? 'Escrever de novo' : 'Escrever o post'}
            descricao="Escrever o post do short" etapa="post_do_short"
            rotuloEmVoo="escrevendo…"
            emVoo={emVoo}
            desabilitado={ocupado}
            onGerar={(provider) => gerar.mutate(provider, { onSuccess: aceitar })}
          />
          {!escrevendo && post.data?.gerado && (
            <SeloDeProvider provider={geradoPor} modelo={ultima.data?.model} />
          )}
          {escrevendo && (
            <span className="text-micro text-fg-2">
              lendo a transcrição deste trecho…
            </span>
          )}
          {gerar.isError && (
            <span className="text-micro text-fg-3">
              {mensagemErro(gerar.error, 'não consegui escrever')}
            </span>
          )}
        </div>

        <section className="space-y-2 border-t border-fio pt-3">
          <label
            htmlFor="post-titulo"
            className="block text-pequeno font-semibold text-fg"
          >
            Título
          </label>
          <input name="titulo" type="text"
            id="post-titulo"
            value={titulo}
            onChange={(e) => mudar({ titulo: e.target.value.slice(0, TITULO_MAX) })}
            placeholder="o que aparece abaixo do vídeo"
            className="w-full rounded-campo border border-fio-2 bg-poco px-2.5 py-2 text-linha font-semibold text-fg outline-none focus-visible:ring-2 focus-visible:ring-foco focus:border-iris"
          />
          {/* O corte visto, não contado: um "62/100" é verdadeiro e não ajuda
              a decidir onde pôr o peso da frase. */}
          {titulo.trim() && (
            <p className="rounded-ladrilho bg-poco px-2 py-1.5 text-pequeno leading-snug">
              <span className="text-fg">{parteVisivel(titulo)}</span>
              {parteEscondida(titulo) && (
                <>
                  <span className="text-fg-2">{parteEscondida(titulo)}</span>
                  <span className="ml-1 font-code text-micro text-fg-2">
                    ← só depois do “mais”
                  </span>
                </>
              )}
            </p>
          )}
          <p className={cn('text-micro leading-relaxed', TONS[tom])}>
            {tom === 'vazio' && post.data?.sem_titulo ? SEM_TITULO_PARA_SAIR : recadoDoTitulo(tom)}
          </p>
        </section>

        <section className="space-y-2 border-t border-fio pt-3">
          <label
            htmlFor="post-descricao"
            className="block text-pequeno font-semibold text-fg"
          >
            Descrição
          </label>
          <textarea name="descricao"
            id="post-descricao"
            value={descricao}
            onChange={(e) => mudar({ descricao: e.target.value })}
            rows={3}
            placeholder="o contexto de quem já parou"
            className="w-full resize-none rounded-campo border border-fio-2 bg-poco px-2.5 py-2 text-corpo leading-relaxed text-fg outline-none focus-visible:ring-2 focus-visible:ring-foco focus:border-iris"
          />
          <p className="text-micro leading-relaxed text-fg-2">
            Não escreva o link do corte longo: o sistema o acrescenta sozinho quando o corte já
            está publicado.
          </p>
        </section>

        <section className="space-y-2 border-t border-fio pt-3">
          <label
            htmlFor="post-tags"
            className="block text-pequeno font-semibold text-fg"
          >
            Hashtags
          </label>
          <input name="hashtags" type="text"
            id="post-tags"
            value={tags}
            onChange={(e) => mudar({ tags: e.target.value })}
            placeholder="juros financiamento economia"
            className="w-full rounded-campo border border-fio-2 bg-poco px-2.5 py-2 font-code text-pequeno text-fg outline-none focus-visible:ring-2 focus-visible:ring-foco focus:border-iris"
          />
          {/* Cada plataforma corta num ponto. Sem isto o operador escreve dez
              achando que todas valem em todo lugar. */}
          {hashtags.length > 0 && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-code text-micro tabular-nums text-fg-2">
              {cortePorPlataforma(hashtags.length).map(({ plataforma, usa }) => (
                <span key={plataforma}>
                  {plataforma}: <span className="text-fg-3">{usa}</span>
                  {usa < hashtags.length && ` de ${hashtags.length}`}
                </span>
              ))}
            </div>
          )}
        </section>

        <div className="flex flex-wrap items-center gap-2 border-t border-fio pt-3">
          <Button variant="secundario"
            size="pq"
            disabled={ocupado}
            onClick={() => {
              salvar.mutate({ titulo, descricao, hashtags });
              onClose();
            }}
          >
            Gravar o post
          </Button>
          {/* Sem post escrito a publicação NÃO quebra — ela cai no texto da
              curadoria, como sempre fez. Dizer isso aqui evita a leitura de que
              esta etapa virou obrigatória. */}
          {!post.data?.gerado && (
            <span className="text-micro leading-relaxed text-fg-2">
              {post.data?.sem_titulo ? SEM_TITULO_PARA_SAIR : `Sem isto, a publicação usa “${short.titulo}”.`}
            </span>
          )}
          {salvar.isError && (
            <span className="text-micro text-fg-3">
              {mensagemErro(salvar.error, 'não consegui gravar')}
            </span>
          )}
        </div>
      </div>
    </Modal>
  );
}
