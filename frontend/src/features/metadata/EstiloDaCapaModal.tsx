import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Icon } from '@/components/ui/icon';
import { Modal } from '@/components/ui/modal';
import type { EstiloDaCapaTiktok } from '@/types/presets';
import { useCorte } from '@/features/editor/useCortes';
import { marcasDoCorte } from '@/shared/palco/marcasDoCorte';
import { mensagemErro } from '@/lib/mensagemErro';
import { ComponentesDaCapa, EscolhaDoEstilo } from './ControlesDaCapa';
import { comPosicao, rascunhoDoSalvo } from './estiloDaCapa';
import { PresetsDaCapa } from './PresetsDaCapa';
import { PreviaDaCapa } from './PreviaDaCapa';
import { useEstiloDaCapa, useGravarEstiloDaCapa, usePreviaDaCapa } from './useEstiloDaCapa';

// D-933: "Estilizar capa" — o estilo da capa do TikTok do CANAL, como o modal
// de posição faz com o palco: escolher o desenho, mostrar ou esconder cada
// componente, arrastá-los na prévia e guardar presets. Salvar grava para o
// canal; quem chamou refaz a capa deste corte. D-947: sem corte (a tela de
// Canais), a prévia vai com a área da arte vazia e o texto de exemplo.

/** O texto da prévia quando não há corte: mostra onde a etiqueta cabe. */
export const ETIQUETA_DE_EXEMPLO = 'Texto da capa';

type Props = {
  open: boolean;
  onClose: () => void;
  /** Ausente na tela de Canais: o estilo do canal sem um corte na mão. */
  corteId?: string;
  /** O texto que a capa leva, para a prévia mostrar a capa de verdade. */
  etiqueta: string;
  /** Se o corte já tem capa: salvar a refaz. Sem capa, só grava o estilo. */
  refazCapa?: boolean;
  onSalvou?: () => void;
};

/** D-1208: o rascunho difere do estilo gravado no canal. */
function mudouOEstilo(rascunho: EstiloDaCapaTiktok, salvo: Parameters<typeof rascunhoDoSalvo>[0] | undefined) {
  return !salvo || JSON.stringify(rascunho) !== JSON.stringify(rascunhoDoSalvo(salvo));
}

export function EstiloDaCapaModal({
  open,
  onClose,
  corteId,
  etiqueta,
  refazCapa = false,
  onSalvou,
}: Props) {
  const alvo = { corteId };
  const corte = useCorte(open ? corteId : undefined).data;
  const salvo = useEstiloDaCapa(alvo);
  const [rascunho, setRascunho] = useState<EstiloDaCapaTiktok | null>(null);
  const atual = rascunho ?? (salvo.data ? rascunhoDoSalvo(salvo.data.salvo) : null);
  const previa = usePreviaDaCapa(alvo, atual);
  const painel = previa.data ?? salvo.data;
  const gravar = useGravarEstiloDaCapa(alvo);

  const fechar = () => {
    setRascunho(null);
    onClose();
  };

  return (
    <Modal
      open={open} pendente={rascunho !== null && mudouOEstilo(rascunho, salvo.data?.salvo)}
      onClose={fechar}
      size="xl"
      title="Estilizar capa do TikTok"
      description={
        'Vale para todas as capas do canal. Arraste os componentes na prévia; o que fica sob o véu some na vitrine do perfil.' +
        (corteId ? '' : ' Sem corte, a prévia vai sem a arte e com um texto de exemplo.')
      }
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          <Button type="button" variant="fantasma" size="pq" onClick={() => setRascunho({})}>
            <Icon name="rotate-ccw" />
            Restaurar padrão
          </Button>
          <div className="flex gap-2">
            <Button type="button" variant="fantasma" size="pq" onClick={fechar}>
              Cancelar
            </Button>
            <Button
              type="button"
              size="pq"
              variant="secundario"
              disabled={!atual}
              carregando={gravar.isPending}
              onClick={() => atual && gravar.mutate(atual, { onSuccess: () => (onSalvou?.(), fechar()) })}
            >
              <Icon name="save" />
              {refazCapa ? 'Salvar e refazer a capa' : 'Salvar o estilo'}
            </Button>
          </div>
        </div>
      }
    >
      {!painel || !atual ? (
        <p role="status" className="text-pequeno text-fg-3">
          <Icon name="loader-2" className="mr-1 inline animate-spin motion-reduce:animate-none" />
          carregando o estilo da capa…
        </p>
      ) : (
        <div className="relative flex flex-wrap items-start gap-5">
          <PreviaDaCapa
            painel={painel}
            etiqueta={etiqueta}
            arte={salvo.data?.arte ?? ''}
            marcas={marcasDoCorte(corte)}
            onSoltar={(componente, retangulo) => setRascunho(comPosicao(atual, componente, retangulo))}
          />
          <div className="grid min-w-[260px] flex-1 content-start gap-4">
            <EscolhaDoEstilo painel={painel} rascunho={atual} onMudar={setRascunho} semCorte={!corteId} />
            <ComponentesDaCapa painel={painel} rascunho={atual} onMudar={setRascunho} />
            <PresetsDaCapa rascunho={atual} onAplicar={setRascunho} />
            {gravar.error && (
              <p role="alert" className="text-pequeno text-erro">
                {mensagemErro(gravar.error, 'erro desconhecido')}
              </p>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}

/** O botão do slot da capa que abre o modal (D-933); salvar refaz a capa, se ela existe. */
export function EstilizarCapa({
  ocupado,
  ...props
}: Omit<Props, 'open' | 'onClose'> & { ocupado: boolean }) {
  const [aberto, setAberto] = useState(false);
  return (
    <>
      <Button
        type="button"
        size="pq"
        variant="secundario"
        disabled={ocupado}
        onClick={() => setAberto(true)}
        title="Escolhe o estilo da capa do canal, o que aparece e onde cada componente fica."
      >
        <Icon name="palette" />
        Estilizar capa
      </Button>
      {/* Montado só aberto: fechado, o painel (que traz a arte inteira) nem é pedido. */}
      {aberto && <EstiloDaCapaModal {...props} open onClose={() => setAberto(false)} />}
    </>
  );
}
