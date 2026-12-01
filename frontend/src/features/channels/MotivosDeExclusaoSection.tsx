// D-1006: seção "Motivos de excluir um corte" na tela de Canais. Até a D-1005 a
// lista era fixa no código; agora é do canal (ADR-0012). Acrescentar põe um
// chip novo no diálogo dali para frente; esconder o tira dos chips sem apagar o
// histórico — os cortes que já saíram por ele continuam contados nas análises.
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { mensagemErro } from '@/lib/mensagemErro';
import { cn } from '@/lib/utils';
import type { MotivoDeExclusao } from '@/features/channels/api/motivosDeExclusao';
import { useEditarMotivosDeExclusao, useMotivosDeExclusao } from './useMotivosDeExclusao';

export function MotivosDeExclusaoSection() {
  const query = useMotivosDeExclusao();
  const { acrescentar, mostrar } = useEditarMotivosDeExclusao();
  const [nome, setNome] = useState('');
  const digitouMotivo = nome.trim() !== '';
  useAlteracaoPendente(digitouMotivo); // D-1249: o motivo novo só entra no "Acrescentar".

  function aoAcrescentar(evento: FormEvent) {
    evento.preventDefault();
    if (!digitouMotivo) return;
    acrescentar.mutate(nome, { onSuccess: () => setNome('') });
  }

  // A falha da leitura é o estado de erro da seção; a de gravar fica junto do formulário.
  const falha = acrescentar.error ?? mostrar.error;

  return (
    <section className="grid gap-3 rounded-campo border border-fio bg-painel-solido p-5">
      <h2 className="text-lg font-semibold text-fg">Motivos de excluir um corte</h2>
      <p className="text-sm text-fg-2">
        Os chips que aparecem ao excluir um corte proposto pela IA. Esconder tira o chip do diálogo; os
        cortes que já saíram por ele continuam contados nas análises.
      </p>
      {query.isError && !query.data && (
        <EstadoDeErro
          className="p-5"
          titulo="Não consegui carregar os motivos de exclusão"
          motivo={mensagemErro(query.error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void query.refetch()}
        />
      )}
      {query.data && (
        <ul className="flex flex-wrap gap-1.5" aria-label="Motivos do canal">
          {query.data.motivos.map((motivo) => (
            <ChipDoMotivo
              key={motivo.slug}
              motivo={motivo}
              pending={mostrar.isPending}
              onAlternar={() => mostrar.mutate({ slug: motivo.slug, ativo: !motivo.ativo })}
            />
          ))}
        </ul>
      )}
      <form onSubmit={aoAcrescentar} className="flex flex-wrap items-center gap-2">
        <Input name="rotulo"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
          placeholder="Motivo novo (ex.: Opinião polêmica)"
          maxLength={40}
          aria-label="Nome do motivo novo"
          className="max-w-xs"
        />
        <Button variant="secundario" type="submit" size="pq" disabled={!digitouMotivo || acrescentar.isPending}>
          Acrescentar
        </Button>
      </form>
      {falha && (
        <p role="alert" className="text-xs text-erro">
          {mensagemErro(falha, 'Não foi possível mudar os motivos.')}
        </p>
      )}
    </section>
  );
}

function ChipDoMotivo({
  motivo,
  pending,
  onAlternar,
}: {
  motivo: MotivoDeExclusao;
  pending: boolean;
  onAlternar: () => void;
}) {
  return (
    <li
      className={cn(
        'inline-flex items-center gap-1.5 rounded-etiqueta border px-2 py-[3px] text-pequeno',
        motivo.ativo
          ? 'border-fio-2 bg-poco text-fg'
          : 'border-dashed border-fio-2 text-fg-2',
      )}
    >
      <span className={motivo.ativo ? '' : 'line-through'}>{motivo.rotulo}</span>
      <button
        type="button"
        disabled={pending}
        onClick={onAlternar}
        className="text-micro font-bold text-fg-2 hover:text-fg"
        aria-label={`${motivo.ativo ? 'Esconder' : 'Mostrar'} o motivo ${motivo.rotulo}`}
      >
        {motivo.ativo ? 'Esconder' : 'Mostrar'}
      </button>
    </li>
  );
}
