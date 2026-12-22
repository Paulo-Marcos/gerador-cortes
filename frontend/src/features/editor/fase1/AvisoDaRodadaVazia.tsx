import { Button } from '@/components/ui/button';
import { ICONE_DO_CONCEITO, Icon } from '@/upgrade/Icon';
import type { ProviderIA } from '@/lib/providerIa';
import { NOME_DO_PROVEDOR } from './perguntaDosDesvios';

// RN-50 (issue 577): a rodada que voltou vazia era gravada calada, e o operador rodava de
// novo às cegas. O aviso diz quem não achou e oferece quem ainda não tentou. Rodar é do
// operador: nada dispara sozinho, e com os dois vazios não há o que oferecer.

const PROVEDORES: ProviderIA[] = ['claude', 'gemini'];

interface AvisoDaRodadaVaziaProps {
  /** Quem fez as rodadas vazias seguidas, a mais recente primeiro (vem do backend). */
  semTrechos: ProviderIA[];
  /** Há geração em voo: a oferta espera, para não rodar a mesma etapa em paralelo. */
  gerando: boolean;
  onGerar: (provider: ProviderIA) => void;
}

export function AvisoDaRodadaVazia({ semTrechos, gerando, onGerar }: AvisoDaRodadaVaziaProps) {
  if (semTrechos.length === 0) return null;
  const outro = PROVEDORES.find((provedor) => !semTrechos.includes(provedor));
  return (
    <div
      role="status"
      className="mx-2.5 my-1.5 flex flex-col items-start gap-1.5 rounded-campo border border-aviso bg-aviso/13 px-2.5 py-2"
    >
      <span className="text-pequeno font-semibold text-fg">A IA não achou trechos</span>
      <span className="text-micro leading-[1.4] text-fg-2">
        {outro
          ? `A última rodada, com o ${NOME_DO_PROVEDOR[semTrechos[0]]}, voltou vazia. O ${NOME_DO_PROVEDOR[outro]} pode achar o que ele não viu.`
          : 'O Claude e o Gemini voltaram vazios: pode não haver desvio a tirar neste corte.'}
      </span>
      {outro ? (
        <Button type="button" variant="secundario" size="pq" onClick={() => onGerar(outro)} disabled={gerando}>
          <Icon name={ICONE_DO_CONCEITO.iaGera} size={14} />
          Gerar com o {NOME_DO_PROVEDOR[outro]}
        </Button>
      ) : null}
    </div>
  );
}
