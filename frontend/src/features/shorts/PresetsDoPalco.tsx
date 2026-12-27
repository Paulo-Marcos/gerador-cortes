import { presetsDoEstilo, type EstiloDoPalco } from '@/shared/palco/presetsPorEstilo';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import {
  useLayoutPresets,
  useSaveLayoutPreset,
  useUpdateLayoutPreset,
} from '@/shared/palco/useLayoutPresets';
import type { PalcoShortPreset } from '@/types/presets';
import { ICONE_DO_CONCEITO, Icon } from '@/upgrade/Icon';
import { useApagarPalco, type PalcoAberto } from './apagarPalco';
import { useRelerOPalco } from './relerOPalco';

// D-567: o CRUD de presets sai de dentro do modal do palco.
//
// Ele morava lá como uma classe escondida: 130 linhas de JSX, três estados
// (`nomeNovo`, `renomeando`, `nomeEditado`) e quatro mutações declaradas no topo
// do componente — e nenhum deles usado em mais lugar nenhum. O sintoma é o
// *Divergent Change* do Fowler: o arquivo que descreve COMO A TELA DO SHORT SE
// MONTA precisava ser aberto para mexer no cadastro de presets, que é outro
// assunto e muda por outro motivo.
//
// O que fica aqui é o ciclo inteiro de um preset — criar, aplicar, regravar,
// renomear, apagar. O que o modal continua sabendo é o número da seção e como
// tirar a foto do palco de agora (`comoEstaHoje`), que é dele por natureza: só
// ele conhece os sete controles que compõem o palco.

const FOTO_INCOMPLETA = 'Falta ler o palco do trecho e o padrão do corte para guardar o preset inteiro.';

interface Props {
  /** A foto do palco de agora — o que "Salvar" e "regravar" gravam. */
  comoEstaHoje: () => PalcoShortPreset;
  /** Aplicar COPIA os valores e marca a origem (D-552). */
  onAplicar: (id: string, payload: PalcoShortPreset) => void;
  ocupado: boolean;
  /** `false` = ainda não se sabe tudo o que a foto leva: guardar gravaria um preset incompleto. */
  fotoPronta?: boolean;
  /** A última palavra antes de gravar, com o que o preset tinha; `false` = não grava. */
  antesDeGuardar?: (payload: PalcoShortPreset, anterior?: PalcoShortPreset) => boolean;
  /** D-921: só os presets montados neste estilo do palco aparecem. */
  estilo?: EstiloDoPalco;
  /** RN-81: apagar o preset que o corte segue muda o palco dele, que está em rascunho no modal. */
  palcoAberto?: PalcoAberto;
}

export function PresetsDoPalco({ comoEstaHoje, onAplicar, ocupado, fotoPronta = true, antesDeGuardar = () => true, estilo = 'atual', palcoAberto }: Props) {
  const doEstilo = presetsDoEstilo(useLayoutPresets({ tipo: 'palco_short' }).data ?? [], estilo);
  const reler = useRelerOPalco();
  const salvar = useSaveLayoutPreset(reler);
  const renomear = useUpdateLayoutPreset(reler);
  // D-561: instância separada da do rename de propósito: compartilhá-las faria o
  // aviso de "regravado" piscar também ao renomear.
  const regravar = useUpdateLayoutPreset(reler);
  const { apagar, apagando } = useApagarPalco({ soPerguntaSeUsado: true, aberto: palcoAberto });

  const [nomeNovo, setNomeNovo] = useState('');
  const [renomeando, setRenomeando] = useState<string | null>(null);
  const [nomeEditado, setNomeEditado] = useState('');
  const nomeEmEdicao = doEstilo.find((p) => p.id === renomeando)?.nome;
  useAlteracaoPendente(Boolean(nomeNovo.trim()) || (renomeando !== null && nomeEditado !== nomeEmEdicao));

  const guardarNovo = () => {
    const payload = comoEstaHoje();
    if (!antesDeGuardar(payload)) return;
    salvar.mutate({ nome: nomeNovo.trim(), tipo: 'palco_short', payload }, { onSuccess: () => setNomeNovo('') });
  };
  const regravarEm = (id: string, anterior: PalcoShortPreset) => {
    const payload = comoEstaHoje();
    if (antesDeGuardar(payload, anterior)) regravar.mutate({ id, body: { payload } });
  };

  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5">
        <Input name="nome"
          value={nomeNovo}
          onChange={(e) => setNomeNovo(e.target.value)}
          placeholder="ex.: rosto cheio da live de terça"
          className="h-8 max-w-[260px] text-pequeno"
        />
        <Button variant="secundario"
          size="pq"
          disabled={ocupado || !nomeNovo.trim() || !fotoPronta || salvar.isPending} title={fotoPronta ? undefined : FOTO_INCOMPLETA}
          onClick={guardarNovo}
        >
          {salvar.isPending ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="save" />}
          Salvar
        </Button>
      </div>

      <ul className="mt-2 space-y-1">
        {doEstilo.map((preset) => (
          <li
            key={preset.id}
            className="flex flex-wrap items-center gap-1.5 rounded-ladrilho border border-fio px-2 py-1.5"
          >
            {renomeando === preset.id ? (
              <>
                <Input name="nome"
                  value={nomeEditado}
                  onChange={(e) => setNomeEditado(e.target.value)}
                  className="h-7 max-w-[200px] text-pequeno"
                  autoFocus
                />
                <Button variant="secundario"
                  size="pq"
                  disabled={!nomeEditado.trim() || renomear.isPending}
                  onClick={() =>
                    renomear.mutate(
                      { id: preset.id, body: { nome: nomeEditado.trim() } },
                      { onSuccess: () => setRenomeando(null) },
                    )
                  }
                >
                  ok
                </Button>
                <Button size="pq" variant="fantasma" onClick={() => setRenomeando(null)}>
                  cancelar
                </Button>
              </>
            ) : (
              <>
                <span className="min-w-0 flex-1 truncate text-pequeno">{preset.nome}</span>
                <Button
                  size="pq"
                  variant="secundario"
                  disabled={ocupado}
                  onClick={() => onAplicar(preset.id, preset.payload as unknown as PalcoShortPreset)}
                >
                  aplicar
                </Button>
                {/* D-561: regravar o preset com o palco de agora.
                    Sem isto, MUDAR um preset era salvar outro com nome parecido. */}
                <Button
                  size="pq"
                  variant="fantasma"
                  title={fotoPronta ? 'Grava neste preset o palco que está montado agora' : FOTO_INCOMPLETA}
                  disabled={ocupado || !fotoPronta || regravar.isPending}
                  onClick={() => regravarEm(preset.id, preset.payload as unknown as PalcoShortPreset)}
                >
                  <Icon name="refresh-cw" />
                  regravar
                </Button>
                {/* Regravar não muda nada visível: sem este aviso, o botão parece quebrado. */}
                {regravar.isSuccess && regravar.variables?.id === preset.id && (
                  <span className="font-code text-micro text-iris-2">
                    regravado
                  </span>
                )}
                <Button
                  size="pq"
                  variant="fantasma"
                  aria-label={`Renomear ${preset.nome}`}
                  onClick={() => {
                    setRenomeando(preset.id);
                    setNomeEditado(preset.nome);
                  }}
                >
                  <Icon name={ICONE_DO_CONCEITO.renomear} />
                </Button>
                <Button
                  size="pq"
                  variant="fantasma"
                  aria-label={`Apagar ${preset.nome}`}
                  disabled={apagando}
                  onClick={() => void apagar(preset)}
                >
                  <Icon name="trash-2" />
                </Button>
              </>
            )}
          </li>
        ))}
        {doEstilo.length === 0 && (
          <li className="text-micro text-fg-2">
            Nenhum preset de short ainda. Os do horizontal têm nomes de cena do OBS e continuam
            servindo de atalho para os recortes — estes aqui são seus.
          </li>
        )}
      </ul>
    </>
  );
}
