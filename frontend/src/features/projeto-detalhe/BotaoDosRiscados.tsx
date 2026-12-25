import { Button } from '@/components/ui/button';
import { Icon } from '@/components/ui/icon';
import { rotuloDosRiscados } from './cortesDoWorkspace';

export type RiscadosDaTela = {
  /** Quantos riscados a busca e o "No ar" deixariam passar. */
  total: number;
  aVista: boolean;
  alternar: () => void;
};

/** Mostra ou oculta os riscados na lista e no mapa. Sem riscado, não há o que oferecer. */
export function BotaoDosRiscados({ total, aVista, alternar }: RiscadosDaTela) {
  if (total === 0) return null;
  return (
    <Button variant="fantasma" size="pq" onClick={alternar}>
      <Icon name={aVista ? 'eye-off' : 'eye'} />
      {rotuloDosRiscados(total, aVista)}
    </Button>
  );
}
