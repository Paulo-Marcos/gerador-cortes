import { useState, type ReactNode } from 'react';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { IconButton } from '@/components/ui/icon-button';
import { Popover, PopoverContent, PopoverFechar, PopoverTrigger } from '@/components/ui/popover';
import { mensagemErro } from '@/lib/mensagemErro';
import type { Corte } from '@/types/models';
import { Icon } from '@/upgrade/Icon';
import { FERRAMENTA_TEXTO } from '../salaDoEditor';
import { FormularioDaPassagem, RASCUNHO_VAZIO, type RascunhoDaPassagem } from './FormularioDaPassagem';
import { PassagensDoCorte } from './PassagensDoCorte';
import { avisoDeGuardado } from './regrasDaPassagem';
import { useDesfazerPassagem, useGuardarPassagem, usePassagensDoCorte, useTemas } from './usePassagensDoCorte';

interface GuardarParaTemaProps {
  /** O corte como está na tela, com o ajuste de borda ainda não salvo. */
  corte: Corte;
  currentTime: number;
  /** O caminho para a página dos temas, ao lado do que foi guardado deste corte. */
  verTemas?: ReactNode;
}

/** A barra de "Riscar corte" e "Aprovar corte" flutua no pé da janela: o painel para antes
 *  dela e rola por dentro, porque fica aberto enquanto se decide sobre o corte. */
const ACIMA_DA_BARRA_DE_ACAO = 80;

/**
 * RN-60: guardar uma passagem da live para um vídeo temático, sem sair do corte. O painel
 * fica aberto enquanto se usa o player: é ouvindo que se acha onde a passagem começa.
 */
export function GuardarParaTema({ corte, currentTime, verTemas }: GuardarParaTemaProps) {
  const [aberto, setAberto] = useState(false);
  const [rascunho, setRascunho] = useState(RASCUNHO_VAZIO);
  const mudarRascunho = (mudanca: Partial<RascunhoDaPassagem>) => setRascunho((r) => ({ ...r, ...mudanca }));
  const passagens = usePassagensDoCorte(corte.id);
  const quantas = passagens.data?.length ?? 0;
  return (
    <Popover open={aberto} onOpenChange={setAberto}>
      <PopoverTrigger className={FERRAMENTA_TEXTO}>
        <Icon name="bookmark" />
        Guardar para um tema{quantas > 0 ? ` · ${quantas}` : ''}
      </PopoverTrigger>
      <PopoverContent
        align="end"
        collisionPadding={{ bottom: ACIMA_DA_BARRA_DE_ACAO }}
        aria-label="Guardar para um tema"
        onInteractOutside={(e) => e.preventDefault()}
        className="max-h-[var(--radix-popover-content-available-height)] w-[340px] overflow-y-auto"
      >
        <PainelDoTema
          corte={corte}
          currentTime={currentTime}
          passagens={passagens}
          rascunho={rascunho}
          onRascunho={mudarRascunho}
          verTemas={verTemas}
        />
      </PopoverContent>
    </Popover>
  );
}

interface PainelDoTemaProps extends GuardarParaTemaProps {
  passagens: ReturnType<typeof usePassagensDoCorte>;
  rascunho: RascunhoDaPassagem;
  onRascunho: (mudanca: Partial<RascunhoDaPassagem>) => void;
}

function PainelDoTema({
  corte,
  currentTime,
  passagens,
  rascunho,
  onRascunho,
  verTemas,
}: PainelDoTemaProps) {
  const temas = useTemas();
  const guardar = useGuardarPassagem(corte.id);
  const desfazer = useDesfazerPassagem();
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h3 className="text-corpo font-semibold text-fg">Guardar para um tema</h3>
        <PopoverFechar asChild>
          <IconButton variant="fantasma" size="pq" aria-label="Fechar" title="Fechar">
            <Icon name="x" />
          </IconButton>
        </PopoverFechar>
      </div>
      <FormularioDaPassagem
        corte={corte}
        currentTime={currentTime}
        temas={temas.data ?? []}
        guardando={guardar.isPending}
        rascunho={rascunho}
        onRascunho={(mudanca) => {
          guardar.reset();
          onRascunho(mudanca);
        }}
        // O tema fica para a próxima passagem; na falha, tudo o que foi escrito fica.
        onGuardar={(passagem) => guardar.mutate(passagem, { onSuccess: () => onRascunho({ anotacao: '' }) })}
      />
      <p role="status" className="text-pequeno text-ok empty:hidden">
        {guardar.data ? avisoDeGuardado(guardar.data, guardar.variables?.anotacao ?? '') : null}
      </p>
      <section className="flex flex-col gap-2 border-t border-fio pt-3">
        <div className="flex items-center justify-between gap-2">
          <h4 className="text-pequeno font-semibold text-fg-2">Guardado deste corte</h4>
          {verTemas}
        </div>
        {passagens.isError && !passagens.data ? (
          <EstadoDeErro
            className="p-4"
            titulo="Não foi possível ver o que já foi guardado"
            motivo={mensagemErro(passagens.error, 'O backend não respondeu. Tente de novo.')}
            aoTentar={() => void passagens.refetch()}
          />
        ) : passagens.isPending ? (
          <p className="text-pequeno text-fg-3">Carregando…</p>
        ) : (
          <PassagensDoCorte
            passagens={passagens.data}
            tirando={desfazer.isPending ? desfazer.variables : undefined}
            onTirar={(id) => {
              guardar.reset();
              desfazer.mutate(id);
            }}
          />
        )}
      </section>
    </div>
  );
}
