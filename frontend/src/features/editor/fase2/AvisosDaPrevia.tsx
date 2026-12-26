import type { ComponentProps } from 'react';
import type { Corte } from '@/types/models';
import { AlertaCenasForaDoCorte } from './AlertaCenasForaDoCorte';
import { AvisoDasRegioes } from './AvisoDasRegioes';

type Props = ComponentProps<typeof AlertaCenasForaDoCorte> & { regioes: Corte['aviso_das_regioes'] };

/** O que o operador precisa saber antes de olhar a prévia, nos dois arranjos da Pós. */
export function AvisosDaPrevia({ regioes, ...cenas }: Props) {
  return (
    <>
      <AlertaCenasForaDoCorte {...cenas} />
      <AvisoDasRegioes aviso={regioes} />
    </>
  );
}
