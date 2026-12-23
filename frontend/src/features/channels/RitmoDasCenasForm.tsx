// D-1338: formulário "burro" do ritmo de leitura das cenas. Sem I/O: recebe o ritmo do canal
// e devolve o novo por `onSave`. Os limites vêm do backend, dono da regra (RN-59); aqui eles
// só se repetem para avisar antes do clique.
import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { RitmoDasCenas, RitmoDasCenasPayload } from '@/features/channels/api/ritmoDasCenas';
import { Icon } from '@/upgrade/Icon';

interface Props {
  ritmo: RitmoDasCenas;
  pending: boolean;
  erroDoServidor: string | null;
  onSave: (ritmo: RitmoDasCenasPayload) => void;
}

const PALAVRAS_DO_EXEMPLO = 20;

const inteiroEntre = (texto: string, minimo: number, maximo: number) => {
  const valor = Number(texto);
  return texto.trim() !== '' && Number.isInteger(valor) && valor >= minimo && valor <= maximo;
};

/** O aviso do ritmo digitado, ou null quando ele pode ser salvo. */
export function erroDoRitmo(palavras: string, maximo: string, limites: RitmoDasCenas): string | null {
  const { ritmo_minimo, ritmo_maximo, tempo_maximo_menor_seg, tempo_maximo_maior_seg } = limites;
  if (!inteiroEntre(palavras, ritmo_minimo, ritmo_maximo)) {
    return `O ritmo de leitura vai de ${ritmo_minimo} a ${ritmo_maximo} palavras por minuto, sem casas decimais.`;
  }
  if (!inteiroEntre(maximo, tempo_maximo_menor_seg, tempo_maximo_maior_seg)) {
    return `O tempo máximo da cena vai de ${tempo_maximo_menor_seg} a ${tempo_maximo_maior_seg} segundos, sem casas decimais.`;
  }
  return null;
}

/** O que o ritmo digitado faz com um card de exemplo, para escolher vendo o efeito. */
export function exemploDoRitmo(palavras: number, maximo: number, segundosParaAchar: number): string {
  const segundos = Math.min(maximo, segundosParaAchar + (PALAVRAS_DO_EXEMPLO * 60) / palavras);
  const tempo = segundos.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
  return `Um card de ${PALAVRAS_DO_EXEMPLO} palavras fica ${tempo} s em tela.`;
}

export function RitmoDasCenasForm({ ritmo, pending, erroDoServidor, onSave }: Props) {
  const [palavras, setPalavras] = useState(String(ritmo.palavras_por_minuto));
  const [maximo, setMaximo] = useState(String(ritmo.tempo_maximo_seg));

  // Ressincroniza quando o ritmo gravado muda (recarga ou salvamento).
  useEffect(() => {
    setPalavras(String(ritmo.palavras_por_minuto));
    setMaximo(String(ritmo.tempo_maximo_seg));
  }, [ritmo.palavras_por_minuto, ritmo.tempo_maximo_seg]);

  useAlteracaoPendente(palavras !== String(ritmo.palavras_por_minuto) || maximo !== String(ritmo.tempo_maximo_seg));

  const erroDigitado = erroDoRitmo(palavras, maximo, ritmo);
  const erro = erroDigitado ?? erroDoServidor;
  const bloqueado = pending || erroDigitado !== null;

  const submeter = (e: React.FormEvent) => {
    e.preventDefault();
    if (bloqueado) return;
    onSave({ palavras_por_minuto: Number(palavras), tempo_maximo_seg: Number(maximo) });
  };

  const voltarAoPadrao = () => {
    setPalavras(String(ritmo.padrao_palavras_por_minuto));
    setMaximo(String(ritmo.padrao_tempo_maximo_seg));
  };

  return (
    <form onSubmit={submeter} className="grid gap-3">
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="ritmo-palavras">Ritmo (palavras por minuto)</Label>
          <Input
            name="palavras_por_minuto"
            id="ritmo-palavras"
            type="number"
            inputMode="numeric"
            step="any"
            value={palavras}
            onChange={(e) => setPalavras(e.target.value)}
            aria-invalid={erro !== null}
            className="w-24"
          />
        </div>
        <div className="grid gap-1">
          <Label htmlFor="ritmo-maximo">Tempo máximo da cena (s)</Label>
          <Input
            name="tempo_maximo_seg"
            id="ritmo-maximo"
            type="number"
            inputMode="numeric"
            step="any"
            value={maximo}
            onChange={(e) => setMaximo(e.target.value)}
            aria-invalid={erro !== null}
            className="w-24"
          />
        </div>
        <span className="pb-2 text-micro text-fg-3">
          padrão: {ritmo.padrao_palavras_por_minuto} palavras por minuto, até {ritmo.padrao_tempo_maximo_seg} s
        </span>
      </div>

      {erroDigitado === null && (
        <p className="text-sm text-fg-2">
          {exemploDoRitmo(Number(palavras), Number(maximo), ritmo.segundos_para_achar)}
        </p>
      )}
      {erro && (
        <p role="alert" className="text-xs text-erro">
          {erro}
        </p>
      )}

      <AcoesDoRitmo pending={pending} bloqueado={bloqueado} onPadrao={voltarAoPadrao} />
    </form>
  );
}

function AcoesDoRitmo({ pending, bloqueado, onPadrao }: { pending: boolean; bloqueado: boolean; onPadrao: () => void }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <button
        type="button"
        onClick={onPadrao}
        disabled={pending}
        className="inline-flex items-center gap-1 text-xs text-fg-2 hover:text-fg disabled:opacity-40"
      >
        <Icon name="rotate-ccw" />
        Voltar ao padrão
      </button>
      <Button variant="secundario" type="submit" disabled={bloqueado}>
        {pending && <Icon name="loader-2" className="animate-spin" />}
        Salvar tempo de leitura
      </Button>
    </div>
  );
}
