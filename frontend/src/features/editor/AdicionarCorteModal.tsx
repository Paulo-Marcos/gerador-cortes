import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Modal } from '@/components/ui/modal';
import { Tooltip } from '@/components/ui/tooltip';
import { useToast } from '@/components/ui/toaster';
import { cortesApi } from '@/features/editor/api/cortes';
import { corteKey, cortesProjetoKey } from '@/features/editor/useCortes';
import type { Corte } from '@/types/models';
import { hmsParaSeg, segParaHms, validarHms } from './timeUtils';
import { Icon } from '@/upgrade/Icon';
import { mensagemErro } from '@/lib/mensagemErro';

// F-056: criar corte manualmente a partir de [inicio_hms, fim_hms].
// D-382: nao dispara mais a busca automatica de trechos a remover via Gemini
// (o usuario nao usa mais essa etapa); quem quiser trechos sugeridos usa os
// fluxos manuais existentes (Gerar trechos / Analise IA) depois de criado.

interface Props {
  open: boolean;
  onClose: () => void;
  projetoId: string;
  onCreated?: (corte: Corte) => void;
  /** D-378: quando informado (aberto de dentro do Editor, com player ativo),
   *  mostra um botao "usar tempo atual" ao lado de inicio/fim. Ausente na
   *  tela do projeto (sem player) — os botoes ficam ocultos. */
  getCurrentTime?: () => number;
}

type Fase = 'form' | 'criando';

/** D-1208: há horário ou título digitado que o "Criar corte" ainda não levou. */
function digitouNoCorte(inicio: string, fim: string, titulo: string) {
  return inicio !== '00:00:00' || fim !== '00:00:00' || titulo !== '';
}

export function AdicionarCorteModal({
  open,
  onClose,
  projetoId,
  onCreated,
  getCurrentTime,
}: Props) {
  const qc = useQueryClient();
  const { notify } = useToast();

  const [inicio, setInicio] = useState('00:00:00');
  const [fim, setFim] = useState('00:00:00');
  const [titulo, setTitulo] = useState('');
  const [fase, setFase] = useState<Fase>('form');
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setInicio('00:00:00');
    setFim('00:00:00');
    setTitulo('');
    setFase('form');
    setErro(null);
  }, [open]);

  const ocupado = fase !== 'form';
  const podeSubmeter =
    validarHms(inicio) && validarHms(fim) && hmsParaSeg(fim) > hmsParaSeg(inicio);

  function usarTempoAtual(campo: 'inicio' | 'fim') {
    if (!getCurrentTime) return;
    const hms = segParaHms(getCurrentTime());
    if (campo === 'inicio') setInicio(hms);
    else setFim(hms);
  }

  async function submeter() {
    if (!podeSubmeter || ocupado) return;
    setErro(null);
    setFase('criando');

    let corteCriado: Corte;
    try {
      corteCriado = await cortesApi.criarCorteManual(projetoId, {
        inicio_hms: inicio,
        fim_hms: fim,
        titulo_proposto: titulo.trim() || null,
      });
    } catch (e) {
      setFase('form');
      setErro(mensagemErro(e, 'Falha ao criar corte.'));
      return;
    }

    qc.invalidateQueries({ queryKey: cortesProjetoKey(projetoId) });
    qc.setQueryData(corteKey(corteCriado.id), corteCriado);
    notify(`Corte #${corteCriado.numero} criado.`, { tone: 'success' });
    onCreated?.(corteCriado);
    onClose();
  }

  const labelAcao = fase === 'criando' ? 'Criando corte...' : 'Criar corte';

  return (
    <Modal
      open={open} pendente={!ocupado && digitouNoCorte(inicio, fim, titulo)}
      onClose={ocupado ? () => {} : onClose}
      title="Adicionar corte manualmente"
      description="Informe início e fim em HH:MM:SS."
      footer={
        <>
          <Button type="button" variant="secundario" onClick={onClose} disabled={ocupado}>
            Cancelar
          </Button>
          <Button variant="secundario" type="button" onClick={submeter} disabled={!podeSubmeter || ocupado}>
            {ocupado ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="plus" />}
            {labelAcao}
          </Button>
        </>
      }
    >
      <div className="grid gap-3">
        <div className="grid grid-cols-2 gap-3">
          <label className="grid gap-1.5">
            <span className="text-micro font-semibold tracking-[0.08em] text-fg-3">
              Início
            </span>
            <div className="flex gap-1.5">
              <input name="inicio_hms"
                type="text"
                value={inicio}
                onChange={(event) => setInicio(event.target.value)}
                placeholder="00:00:00"
                className="h-9 min-w-0 flex-1 rounded-campo border border-fio-2 bg-painel-solido px-2.5 font-mono text-sm text-fg outline-none focus-visible:ring-2 focus-visible:ring-foco"
                disabled={ocupado}
                aria-invalid={!validarHms(inicio)}
              />
              {getCurrentTime && (
                <Tooltip label="Usar tempo atual do player" side="top">
                  <Button
                    type="button"
                    variant="secundario"
                    size="pq" soIcone
                    onClick={() => usarTempoAtual('inicio')}
                    disabled={ocupado}
                    aria-label="Usar tempo atual como início"
                  >
                    <Icon name="clock-3" />
                  </Button>
                </Tooltip>
              )}
            </div>
          </label>
          <label className="grid gap-1.5">
            <span className="text-micro font-semibold tracking-[0.08em] text-fg-3">
              Fim
            </span>
            <div className="flex gap-1.5">
              <input name="fim_hms"
                type="text"
                value={fim}
                onChange={(event) => setFim(event.target.value)}
                placeholder="00:01:00"
                className="h-9 min-w-0 flex-1 rounded-campo border border-fio-2 bg-painel-solido px-2.5 font-mono text-sm text-fg outline-none focus-visible:ring-2 focus-visible:ring-foco"
                disabled={ocupado}
                aria-invalid={!validarHms(fim)}
              />
              {getCurrentTime && (
                <Tooltip label="Usar tempo atual do player" side="top">
                  <Button
                    type="button"
                    variant="secundario"
                    size="pq" soIcone
                    onClick={() => usarTempoAtual('fim')}
                    disabled={ocupado}
                    aria-label="Usar tempo atual como fim"
                  >
                    <Icon name="clock-3" />
                  </Button>
                </Tooltip>
              )}
            </div>
          </label>
        </div>

        <label className="grid gap-1.5">
          <span className="text-micro font-semibold tracking-[0.08em] text-fg-3">
            Título (opcional)
          </span>
          <input name="titulo_proposto"
            type="text"
            value={titulo}
            onChange={(event) => setTitulo(event.target.value)}
            placeholder="Deixe vazio para usar 'Corte manual #N'"
            className="h-9 rounded-campo border border-fio-2 bg-painel-solido px-2.5 text-sm text-fg outline-none focus-visible:ring-2 focus-visible:ring-foco"
            disabled={ocupado}
            maxLength={500}
          />
        </label>

        {!podeSubmeter && validarHms(inicio) && validarHms(fim) && (
          <p className="text-xs text-erro">O fim precisa ser maior que o início.</p>
        )}
        {(!validarHms(inicio) || !validarHms(fim)) && (
          <p className="text-xs text-fg-3">
            Formato esperado: <span className="font-mono">HH:MM:SS</span> (ex.{' '}
            <span className="font-mono">01:23:45</span>).
          </p>
        )}
        {erro && <p className="text-xs text-erro">{erro}</p>}
      </div>
    </Modal>
  );
}
