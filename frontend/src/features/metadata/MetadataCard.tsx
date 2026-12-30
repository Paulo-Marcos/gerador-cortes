import { Button } from '@/components/ui/button';
import { AcaoDeIa } from '@/components/ui/acao-de-ia';
import { Modal } from '@/components/ui/modal';
import { Icon } from '@/components/ui/icon';
import { Skeleton } from '@/components/ui/skeleton';
import { cn } from '@/lib/utils';
import type { Corte, StatusExportCorte } from '@/types/models';
import { CapasDoModal } from './CapasDoModal';
import { ComoApareceNoYouTube } from './ComoApareceNoYouTube';
import { PromptImportModal } from './PromptImportModal';
import { RodapeDosTextos, TextosDoCorte } from './TextosDoCorte';
import { useMetadataCard } from './useMetadataCard';

export type { PromptModalKind } from './PromptImportModal';

// O corpo de metadados de UM corte (D-729, D-821, D-1167; DIRECAO §7.5): o formulário à
// esquerda, as capas à direita (420 px na tela, 380 px no modal do editor), e o rodapé.
//
// Variantes: `tela` é a página de Metadados (a lista de cortes aprovados é a coluna de contexto
// da casca; aqui entra só o corte aberto, e a tela o recria a cada troca, D-1033); `modal` é o
// mesmo corpo dentro do diálogo do editor, com a descrição e as tags já abertas e o "Fechar".
// O cartão sanfonado, que repetia o corte de cada vez na página inteira, saiu.

export type VarianteDoCard = 'tela' | 'modal';

export function MetadataCard(props: {
  projetoId: string;
  cut: Corte;
  status?: StatusExportCorte;
  innerRef?: (element: HTMLElement | null) => void;
  variant?: VarianteDoCard;
  /** O nome do canal ativo, para o "Como aparece no YouTube". */
  canal?: string;
  onRequestClose?: () => void;
}) {
  const { projetoId, cut, innerRef, onRequestClose, canal, variant = 'tela' } = props;
  const modal = variant === 'modal';
  // O hook guarda no `modal` o que nasce aberto (descrição e tags); a tela os nasce fechados.
  const card = useMetadataCard({ ...props, variant: modal ? 'modal' : 'card' });
  const { generated, metaQuery, meta, thumbnailUrl, capaAmpliada, setCapaAmpliada } = card;

  return (
    <article
      ref={innerRef}
      tabIndex={-1}
      onPaste={card.handlePasteImage}
      aria-label={`Metadados do corte ${cut.numero}`}
      className="flex min-w-0 flex-col gap-4 outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-foco"
    >
      {metaQuery.isLoading && <Carregando />}

      {!metaQuery.isLoading && !generated && <SemMetadados card={card} />}

      {generated && card.desfazerIa && <AvisoDoDesfazer card={card} />}

      {generated && (
        // As duas variantes declaram duas colunas desde `lg`, onde o rodapé já ocupa duas: sem
        // isso o CSS cria a segunda sozinho e o texto das capas decide a largura dela (D-1175).
        // D-1244: na tela a aurora da capa passa por trás, e rótulo, contador e ajuda escritos
        // direto nela davam 1,0 a 1,4 com capa branca no Escuro. O corpo é painel de trabalho,
        // como a coluna e o mapa (§8.1). No modal o fundo já é o do diálogo.
        <section
          className={cn(
            'grid gap-6',
            modal
              ? 'lg:grid-cols-[minmax(0,1fr)_380px]'
              : 'rounded-bloco border border-fio bg-painel p-4 lg:grid-cols-[minmax(0,1fr)_352px] xl:grid-cols-[minmax(0,1fr)_420px]',
          )}
        >
          <div className="flex min-w-0 flex-col gap-4">
            <TextosDoCorte card={card} cut={cut} />
            {!modal && (
              <ComoApareceNoYouTube capaUrl={thumbnailUrl} titulo={card.title} canal={canal} />
            )}
          </div>
          <CapasDoModal card={card} cut={cut} projetoId={projetoId} />
          <RodapeDosTextos card={card} aoFechar={modal ? onRequestClose : undefined} />
        </section>
      )}

      {/* D-556: conferir a moldura de perto exige ver a capa grande. `contain` e não `cover`:
          aqui o assunto é justamente a borda, e recortá-la para preencher a caixa esconderia
          o que se veio olhar. */}
      <Modal
        open={capaAmpliada && Boolean(thumbnailUrl)}
        onClose={() => setCapaAmpliada(false)}
        title="Capa"
        description={meta?.titulo_youtube || undefined}
        size="2xl"
      >
        {thumbnailUrl ? (
          <img
            src={thumbnailUrl}
            alt={meta?.titulo_youtube ?? 'Capa do corte'} width={1280} height={720} loading="lazy"
            className="max-h-[72vh] w-full rounded-capa object-contain"
          />
        ) : null}
      </Modal>

      <PromptImportModal
        corteId={cut.id}
        kind={card.manualKind}
        onClose={() => card.setManualKind(null)}
        onImported={() => {
          card.setManualKind(null);
          card.invalidate();
        }}
      />
    </article>
  );
}

function Carregando() {
  return (
    <div role="status" aria-label="Carregando os metadados do corte" className="grid min-h-[180px] gap-3">
      <Skeleton className="h-10 w-full" />
      <Skeleton className="h-24 w-full" />
    </div>
  );
}

/** Corte sem título gerado: a geração é o único passo, com a IA ou à mão. */
function SemMetadados({ card }: { card: ReturnType<typeof useMetadataCard> }) {
  return (
    // D-1232: a aurora da capa fica atrás. `vidro` não segura a luz (§8.1).
    <section className="grid min-h-[190px] place-items-center rounded-bloco border border-dashed border-fio-2 bg-painel p-5">
      <div className="grid w-[min(520px,100%)] gap-3 text-center">
        <h2 className="text-titulo text-fg">Metadados ainda não gerados</h2>
        <p className="text-corpo text-fg-2">Comece pela geração automática ou abra o fluxo manual com IA.</p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <AcaoDeIa
            rotulo="Gerar metadados"
            etapa="metadados"
            tamanho="md"
            destaque
            emVoo={card.metadadosEmVoo}
            onGerar={(provider) => card.generateMetadataClaude.mutate(provider)}
            aparencia="sala-escura"
            // O rótulo é `iris`: sobre `vidro-2` ele não passa. Um segundo painel passa.
            className="bg-painel"
          />
          <Button type="button" variant="secundario" onClick={() => card.setManualKind('metadata')}>
            <Icon name="wand-sparkles" />
            Manual
          </Button>
        </div>
      </div>
    </section>
  );
}

/** A IA reescreveu tudo: desfazer ou manter (D-746). */
export function AvisoDoDesfazer({ card }: { card: ReturnType<typeof useMetadataCard> }) {
  // RN-74: refazer os capítulos só oferece de volta a descrição.
  const soCapitulos = Object.keys(card.desfazerIa ?? {}).join() === 'descricao_youtube';
  return (
    // D-1244: `vidro` não segura a luz da capa (§8.1); a faixa vai sobre o painel.
    <div role="status" className="flex flex-wrap items-center gap-2 rounded-bloco border border-fio bg-painel px-3 py-2 text-pequeno text-fg-2">
      <span className="flex-1">
        A IA reescreveu {soCapitulos ? 'os capítulos' : 'título, texto da capa, descrição e tags'}.
      </span>
      <Button
        type="button"
        variant="secundario"
        size="pq"
        onClick={() => {
          card.desfazerGeracao();
          card.dispensarDesfazer();
        }}
      >
        Desfazer
      </Button>
      <Button type="button" variant="fantasma" size="pq" onClick={card.dispensarDesfazer}>
        Manter
      </Button>
    </div>
  );
}
