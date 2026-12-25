import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { Icon } from '@/upgrade/Icon';
import type { PlanoDesenhavel, ShortSugerido } from './shortsApi';
import { usePalcoDoShort } from './useShortsDoCorte';

interface Props {
  short: ShortSugerido;
  ocupado: boolean;
  onAcompanhar: (ligado: boolean) => void;
  onEnquadrar: () => void;
  enquadrando: boolean;
  /** O resultado do "enquadrar pelo rosto", que só existe sem palco. */
  veredito: string;
}

/**
 * RN-62: o controle do rosto que AGE neste trecho.
 *
 * Quem decide qual é o plano resolvido, e não o short: um trecho sem nada gravado
 * pode ter palco herdado do corte, e ali o "enquadrar pelo rosto" não muda o vídeo.
 */
export function RostoNoTrecho({ short, ocupado, onAcompanhar, onEnquadrar, enquadrando, veredito }: Props) {
  const plano = usePalcoDoShort(short.id, short.arranjo_palco);

  // A primeira leitura procura o rosto no vídeo e leva um ou dois segundos.
  if (plano.isPending) return <Frase>lendo o trecho…</Frase>;
  if (plano.isError) return <Frase>Não consegui ler o palco deste trecho.</Frase>;

  const rosto = plano.data.rosto;
  if (!rosto) {
    return (
      <>
        <Button variant="secundario" size="pq" disabled={ocupado || enquadrando} onClick={onEnquadrar}>
          <Icon name="scan-face" />
          {enquadrando ? 'olhando…' : 'enquadrar pelo rosto'}
        </Button>
        {veredito && <Frase>{veredito}</Frase>}
      </>
    );
  }

  // Neste arranjo a janela não anda: um interruptor aqui não mudaria nada.
  if (rosto.estado === 'indisponivel') return <Frase>{rosto.motivo}</Frase>;

  return (
    <>
      {/* `aria-disabled`, e não `disabled`: o navegador tira o foco do botão desabilitado,
          e quem usa o teclado o perderia a cada gravação. O clique repetido não passa. */}
      <Switch
        checked={short.acompanhar_rosto}
        onCheckedChange={(ligado) => !ocupado && onAcompanhar(ligado)}
        aria-disabled={ocupado || undefined}
        className="aria-disabled:cursor-progress"
        aria-label="Acompanhar o rosto neste trecho"
      />
      <span className="text-micro text-fg">acompanhar o rosto</span>
      <Frase>{plano.isFetching ? 'procurando o rosto…' : rosto.motivo}</Frase>
    </>
  );
}

/**
 * O aviso embaixo da prévia, só quando a janela NÃO ficou no rosto como pedido.
 * O caso normal se vê na própria prévia.
 */
export function AvisoDoRosto({ plano }: { plano: PlanoDesenhavel | null | undefined }) {
  const rosto = plano?.rosto;
  if (rosto?.estado !== 'no_centro' && rosto?.estado !== 'no_limite') return null;
  return <p className="max-w-[220px] text-center text-micro leading-snug text-fg-2">{rosto.motivo}</p>;
}

function Frase({ children }: { children: string }) {
  return (
    <span role="status" className="min-w-0 flex-1 basis-[180px] text-micro leading-relaxed text-fg-2">
      {children}
    </span>
  );
}
