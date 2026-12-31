import { Button } from '@/components/ui/button';
import { Icon } from '@/upgrade/Icon';
import type { ApontamentoBruto, Julgamento } from './api/avaliacaoBruto';

// RN-92: a marca do operador em cada motivo. O que o app deduziu não acende botão nenhum: vem
// por escrito, com o porquê, para não passar por escolha dele.

const OPCOES = [
  { valor: 'acertou', rotulo: 'Acertou', icone: 'check' },
  { valor: 'nao_acertou', rotulo: 'Não acertou', icone: 'x' },
] as const satisfies readonly { valor: Julgamento; rotulo: string; icone: string }[];

const DEDUZIDO: Record<Julgamento, string> = {
  acertou: 'Sem a sua marca, conta como “Acertou”: você mexeu neste ponto depois da nota.',
  nao_acertou: 'Sem a sua marca, conta como “Não acertou”: o corte foi aprovado sem mudança neste ponto.',
};

interface Props {
  motivo: ApontamentoBruto;
  /** `null` desfaz a marca. */
  onJulgar: (julgamento: Julgamento | null) => void;
  salvando?: boolean;
}

/** Os dois botões da marca: só a do operador os acende. */
export function BotoesDoAcerto({ motivo, onJulgar, salvando = false }: Props) {
  const { julgamento, julgado_por: por } = motivo;
  return (
    <span role="group" aria-label={`A IA acertou em ${motivo.rotulo}?`} className="flex flex-wrap items-center gap-1.5">
      <span className="text-micro text-fg-3">A IA acertou?</span>
      {OPCOES.map(({ valor, rotulo, icone }) => {
        const marcado = por === 'operador' && julgamento === valor;
        return (
          <Button
            key={valor}
            type="button"
            variant="fantasma"
            size="pq"
            // `h-6` perderia para a altura do tamanho `pq`, que o `cn` não reconhece.
            className="max-h-6"
            aria-pressed={marcado}
            disabled={salvando}
            title={marcado ? 'Clique de novo para desfazer a marca' : undefined}
            onClick={() => onJulgar(marcado ? null : valor)}
          >
            <Icon name={icone} />
            {rotulo}
          </Button>
        );
      })}
    </span>
  );
}

/** O que o app concluiu sem a marca, com o porquê. */
export function AcertoDeduzido({ motivo }: Pick<Props, 'motivo'>) {
  const { julgamento, julgado_por: por } = motivo;
  if (por !== 'app' || !julgamento) return null;
  return <span className="block text-micro leading-snug text-fg-3">{DEDUZIDO[julgamento]}</span>;
}

export function AcertoDoMotivo(props: Props) {
  return (
    <span className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1">
      <BotoesDoAcerto {...props} />
      <AcertoDeduzido motivo={props.motivo} />
    </span>
  );
}
