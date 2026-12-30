// RN-84: o controle da fila de UM destino. Ligado, quando a fila passa da meta o
// app publica mais por dia até ela voltar. Vai à parte dos blocos (outra linha no
// banco): mexer aqui não congela os horários do canal, nem o contrário.
import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useToast } from '@/components/ui/toaster';
import type { ControleDaFila } from '@/features/channels/api/escalonamento';
import { FilaDaRede } from '@/features/shorts/FrasesDaFila';
import { mensagemErro } from '@/lib/mensagemErro';
import { Icon } from '@/upgrade/Icon';
import { useResetarEscalonamento } from './useEscalonamento';
import { useSalvarFila } from './useSalvarFila';

interface Props {
  destino: string;
  rotulo: string;
  fila: ControleDaFila;
  padrao: ControleDaFila;
}

const iguais = (a: ControleDaFila, b: ControleDaFila) =>
  a.ligado === b.ligado &&
  a.meta_dias === b.meta_dias &&
  a.maximo_por_dia === b.maximo_por_dia &&
  a.intervalo_extra_min === b.intervalo_extra_min;

export function controleValido(c: ControleDaFila): boolean {
  return [c.meta_dias, c.maximo_por_dia, c.intervalo_extra_min].every(
    (n) => Number.isInteger(n) && n >= 1,
  );
}

export function RitmoDaFilaForm({ destino, rotulo, fila, padrao }: Props) {
  const { notify } = useToast();
  const salvar = useSalvarFila();
  const resetar = useResetarEscalonamento();
  const [valores, setValores] = useState(fila);
  useEffect(() => {
    setValores(fila);
  }, [fila]);
  const mudar = (parte: Partial<ControleDaFila>) => setValores((atual) => ({ ...atual, ...parte }));
  const mudou = !iguais(valores, fila);
  const pending = salvar.isPending || resetar.isPending;
  useAlteracaoPendente(mudou);

  const aoGravar = {
    onSuccess: () => notify(`${rotulo}: controle da fila gravado.`, { tone: 'success' as const }),
    onError: (erro: unknown) =>
      notify(mensagemErro(erro, 'Erro ao gravar o controle da fila.'), { tone: 'error' }),
  };

  return (
    <form
      aria-label={`Fila de ${rotulo}`}
      onSubmit={(e) => {
        e.preventDefault();
        if (controleValido(valores)) salvar.mutate({ destino, fila: valores }, aoGravar);
      }}
      className="grid gap-3 rounded-campo border border-fio bg-app p-3"
    >
      <h3 className="text-corpo font-bold text-fg">Fila de {rotulo}</h3>
      <FilaDaRede plataforma={destino} />
      <label className="flex items-center gap-1.5 text-xs text-fg-2">
        <input
          name="ligado"
          type="checkbox"
          checked={valores.ligado}
          onChange={(e) => mudar({ ligado: e.target.checked })}
        />
        Publicar mais por dia quando a fila crescer
      </label>
      {valores.ligado && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Numero
            id={`${destino}-meta`}
            campo="meta_dias"
            rotulo="Meta da fila (dias)"
            valor={valores.meta_dias}
            onChange={(meta_dias) => mudar({ meta_dias })}
          />
          <Numero
            id={`${destino}-maximo`}
            campo="maximo_por_dia"
            rotulo="Máximo por dia"
            valor={valores.maximo_por_dia}
            onChange={(maximo_por_dia) => mudar({ maximo_por_dia })}
          />
          <Numero
            id={`${destino}-extra`}
            campo="intervalo_extra_min"
            rotulo="Distância dos extras (min)"
            valor={valores.intervalo_extra_min}
            onChange={(intervalo_extra_min) => mudar({ intervalo_extra_min })}
          />
        </div>
      )}
      <p className="text-micro text-fg-2">
        {valores.ligado
          ? 'Os vídeos a mais entram nos próximos dias, em horários extras na hora forte do público. O que já está agendado não muda de lugar.'
          : 'Desligado, a fila segue só os blocos acima, sempre depois do último agendado.'}
      </p>
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          disabled={pending || iguais(fila, padrao)}
          onClick={() => resetar.mutate(`fila:${destino}`, aoGravar)}
          className="inline-flex items-center gap-1 text-xs text-fg-2 hover:text-fg disabled:opacity-40"
        >
          <Icon name="rotate-ccw" />
          Voltar ao padrão
        </button>
        <Button
          variant="secundario"
          type="submit"
          size="pq"
          disabled={pending || !mudou || !controleValido(valores)}
        >
          Salvar fila
        </Button>
      </div>
    </form>
  );
}

function Numero({
  id,
  campo,
  rotulo,
  valor,
  onChange,
}: {
  id: string;
  campo: string;
  rotulo: string;
  valor: number;
  onChange: (valor: number) => void;
}) {
  return (
    <div className="grid gap-1">
      <Label htmlFor={id} className="text-xs text-fg-2">
        {rotulo}
      </Label>
      <Input
        id={id}
        name={campo}
        type="number"
        inputMode="numeric"
        min={1}
        step="any"
        value={valor}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-24"
      />
    </div>
  );
}
