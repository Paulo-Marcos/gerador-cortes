import { ModalActionRow } from './modalPecas';
import { GerarOsMetadados } from './TextosDoCorte';
import type { EstadoDoCard } from './useMetadataCard';

/** RN-33: por que o prompt da capa não pode ser gerado agora, com a saída no lugar do botão. */
export function CapaSemTituloDoCorte({ card }: { card: EstadoDoCard }) {
  return (
    <>
      <p className="text-pequeno text-aviso">
        {card.metadadosEmVoo
          ? 'A IA está escrevendo o título. A capa libera assim que ele chegar.'
          : card.meta?.impedimento_da_capa}
      </p>
      <ModalActionRow>
        <GerarOsMetadados card={card} />
      </ModalActionRow>
    </>
  );
}
