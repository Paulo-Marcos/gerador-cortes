import { nomeDo, type CanalAVista } from './canalVisto';

/** Em que canal o envio vai sair, dito antes do clique. */
export function CanalDeDestino({ canal }: { canal: CanalAVista }) {
  if (canal === undefined) return <span className="block text-micro text-fg-2">Lendo o canal de destino…</span>;
  if (canal === null) return <span className="block text-micro text-aviso">Nenhum canal ativo.</span>;
  return (
    <span className="block text-micro text-fg-2">
      Canal de destino: <strong className="font-bold text-fg">{nomeDo(canal)}</strong>
    </span>
  );
}
