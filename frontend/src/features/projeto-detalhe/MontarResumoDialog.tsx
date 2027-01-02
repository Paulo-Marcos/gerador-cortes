import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { mensagemErro } from '@/lib/mensagemErro';
import { erroDaDuracao, type ResumoDaLive } from './resumoDaLive';
import { useMontarResumo } from './useResumoDaLive';

interface Props {
  projetoId: string;
  resumo: ResumoDaLive;
  aoFechar: () => void;
}

/** RN-93: a duração do resumo e o que o pedido faz, antes de chamar a IA. */
export function MontarResumoDialog({ projetoId, resumo, aoFechar }: Props) {
  const [min, setMin] = useState(String(resumo.duracao_min));
  const [max, setMax] = useState(String(resumo.duracao_max));
  const montar = useMontarResumo(projetoId);
  const erro = erroDaDuracao(min, max, resumo);
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (erro || montar.isPending) return;
    montar.mutate({ duracao_min: Number(min), duracao_max: Number(max) }, { onSuccess: aoFechar });
  };
  return (
    <Dialog
      open
      onClose={aoFechar}
      pendente={min !== String(resumo.duracao_min) || max !== String(resumo.duracao_max)}
      title="Montar resumo da live"
      description="A IA lê a live inteira, escolhe os melhores momentos, mesmo fora dos cortes, e monta o roteiro com a ordem e as perguntas."
      footer={
        <>
          <Button variant="secundario" onClick={aoFechar}>
            Cancelar
          </Button>
          <Button variant="primario" type="submit" form="montar-resumo" disabled={Boolean(erro)} carregando={montar.isPending}>
            Montar resumo
          </Button>
        </>
      }
    >
      <form id="montar-resumo" onSubmit={enviar} className="flex flex-col gap-4">
        <div className="grid grid-cols-2 gap-3">
          <Field rotulo="Mínimo, em minutos">
            <Input name="duracao_min" type="number" inputMode="numeric" value={min} onChange={(e) => setMin(e.target.value)} />
          </Field>
          <Field rotulo="Máximo, em minutos">
            <Input name="duracao_max" type="number" inputMode="numeric" value={max} onChange={(e) => setMax(e.target.value)} />
          </Field>
        </div>
        {erro || montar.isError ? (
          <p role="alert" className="text-pequeno text-erro">
            {erro || mensagemErro(montar.error, 'Não consegui pedir o resumo.')}
          </p>
        ) : null}
        <ul className="flex list-disc flex-col gap-1 pl-5 text-pequeno text-fg-2">
          <li>Nenhum vídeo é gerado agora: você revisa o roteiro e clica em “Gerar vídeo”.</li>
          <li>Ficam de fora os cortes que você riscou e os trechos que você tirou.</li>
          {resumo.resumos.length > 0 ? <li>Este será um resumo novo. Os que já existem ficam como estão.</li> : null}
        </ul>
      </form>
    </Dialog>
  );
}
