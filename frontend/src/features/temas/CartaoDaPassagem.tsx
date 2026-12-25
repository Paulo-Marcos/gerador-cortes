import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { IconButton } from '@/components/ui/icon-button';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { Textarea } from '@/components/ui/textarea';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { segParaHms } from '@/features/editor/timeUtils';
import { cn, formatarDataLive, formatarDuracao } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import { linkNoPontoDaLive } from './regrasDaPagina';
import { useAnotarPassagem } from './usePassagensGuardadas';

/** Acima disto a fala passa das três linhas à vista, e o cartão oferece o resto. */
const FALA_LONGA = 280;

interface CartaoDaPassagemProps {
  passagem: PassagemComOrigem;
  tirando: boolean;
  onTirar: () => void;
}

/** Uma passagem guardada: de que live veio, o que foi dito, o porquê e o que se faz com ela. */
export function CartaoDaPassagem({ passagem, tirando, onTirar }: CartaoDaPassagemProps) {
  const tempos = `${segParaHms(passagem.inicio_seg)} → ${segParaHms(passagem.fim_seg)}`;
  // Dos segundos à vista: 00:01:20 → 00:01:40 tem de dar 0:20, e não 0:19 pelos décimos.
  const duracao = Math.floor(passagem.fim_seg) - Math.floor(passagem.inicio_seg);
  const data = formatarDataLive(passagem.data_da_live);
  const semTitulo = data ? `Live de ${data}` : 'Live sem data';
  const origem = passagem.titulo_da_live ? [passagem.titulo_da_live, data].filter(Boolean).join(' · ') : semTitulo;
  return (
    <li className="flex flex-col gap-3 rounded-cartao border border-fio bg-vidro px-5 py-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 className="min-w-0 break-words text-corpo font-semibold text-fg">{passagem.tema}</h2>
        <p className="min-w-0 break-words text-pequeno text-fg-2">
          {origem} · <span className="font-mono tabular-nums">{tempos}</span> ·{' '}
          <span className="font-mono tabular-nums">{formatarDuracao(duracao)}</span>
        </p>
        <div className="ml-auto flex items-center gap-2">
          <LinkDeAcao asChild>
            <a href={linkNoPontoDaLive(passagem)} target="_blank" rel="noreferrer">
              <Icon name="external-link" size={14} />
              Ver na live
            </a>
          </LinkDeAcao>
          <IconButton
            variant="fantasma"
            size="pq"
            aria-label={`Tirar ${tempos} de “${passagem.tema}”`}
            title="Tirar do tema"
            disabled={tirando}
            onClick={onTirar}
          >
            <Icon name="undo-2" />
          </IconButton>
        </div>
      </div>
      <Fala texto={passagem.fala} />
      <Anotacao passagem={passagem} />
    </li>
  );
}

function Fala({ texto }: { texto: string }) {
  const [inteira, setInteira] = useState(false);
  if (!texto) return <p className="text-corpo text-fg-3">Sem fala transcrita neste intervalo.</p>;
  const longa = texto.length > FALA_LONGA;
  return (
    <div>
      <p className={cn('max-w-[90ch] break-words text-corpo text-fg-2', longa && !inteira && 'line-clamp-3')}>“{texto}”</p>
      {longa ? (
        <LinkDeAcao aria-expanded={inteira} onClick={() => setInteira(!inteira)}>
          {inteira ? 'Mostrar menos' : 'Ver a fala inteira'}
        </LinkDeAcao>
      ) : null}
    </div>
  );
}

function Anotacao({ passagem }: { passagem: PassagemComOrigem }) {
  // `null` = lendo. O rascunho nasce do que está guardado na hora de abrir.
  const [rascunho, setRascunho] = useState<string | null>(null);
  const anotar = useAnotarPassagem();

  if (rascunho === null) {
    return (
      <div className="flex items-start gap-3 border-t border-fio pt-3">
        {passagem.anotacao ? (
          <p className="min-w-0 max-w-[90ch] flex-1 whitespace-pre-wrap break-words text-corpo text-fg">{passagem.anotacao}</p>
        ) : null}
        <LinkDeAcao className={cn('flex-none', passagem.anotacao && 'ml-auto')} onClick={() => setRascunho(passagem.anotacao)}>
          {passagem.anotacao ? 'Editar anotação' : 'Anotar o porquê'}
        </LinkDeAcao>
      </div>
    );
  }
  const salvar = (e: FormEvent) => {
    e.preventDefault();
    anotar.mutate({ id: passagem.id, anotacao: rascunho }, { onSuccess: () => setRascunho(null) });
  };
  return (
    <form onSubmit={salvar} className="flex max-w-[90ch] flex-col gap-2 border-t border-fio pt-3">
      <Field rotulo="Anotação">
        <Textarea name="anotacao" autoFocus value={rascunho} onChange={(e) => setRascunho(e.target.value)} />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" variant="secundario" size="pq" disabled={anotar.isPending}>
          {anotar.isPending ? 'Salvando…' : 'Salvar anotação'}
        </Button>
        <Button type="button" variant="fantasma" size="pq" disabled={anotar.isPending} onClick={() => setRascunho(null)}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
