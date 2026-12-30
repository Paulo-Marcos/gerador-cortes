// RN-89: qual IA faz cada etapa, no canal ativo. Cada escolha salva sozinha, como os
// modelos ao lado; os três botões do topo mudam todas de uma vez.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Segmented } from '@/components/ui/segmented';
import { Switch } from '@/components/ui/switch';
import { useToast } from '@/components/ui/toaster';
import { settingsApi, type IaDaEtapa } from './api';
import { CHAVE_IAS_POR_ETAPA, porGrupo, todasCom, useIasPorEtapa } from './iasPorEtapa';

const NOME_DA_OPCAO: Record<string, string> = {
  as_duas: 'As duas',
  quem_propos: 'A que propôs',
  claude: 'Claude',
  gemini: 'Gemini',
};

const nomeDa = (opcao: string) => NOME_DA_OPCAO[opcao] ?? opcao;

function LinhaDaEtapa({
  etapa,
  salvando,
  onEscolher,
}: {
  etapa: IaDaEtapa;
  salvando: boolean;
  onEscolher: (valor: string) => void;
}) {
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
      <div className="grid min-w-0 flex-[1_1_280px] gap-0.5">
        <span className="text-sm font-semibold text-fg">{etapa.rotulo}</span>
        <span className="text-xs text-fg-2">{etapa.descricao}</span>
        {etapa.valor !== etapa.padrao ? (
          <span className="text-xs text-fg-3">De fábrica: {nomeDa(etapa.padrao)}</span>
        ) : null}
      </div>
      <Segmented
        aria-label={`IA da etapa ${etapa.rotulo}`}
        value={etapa.valor}
        onValueChange={onEscolher}
        opcoes={etapa.opcoes.map((o) => ({ valor: o, rotulo: nomeDa(o), desabilitado: salvando }))}
      />
    </li>
  );
}

function OQueNaoTemEscolha() {
  return (
    <div className="grid gap-1 rounded-campo border border-fio bg-poco p-3 text-xs text-fg-2">
      <strong className="text-fg">O que não tem escolha</strong>
      <span>
        Imagem da capa: só a API do Gemini desenha. O Claude e o Gemini daqui escrevem o pedido dela.
      </span>
      <span>
        Ajuste de uma cena só: usa a IA que criou as cenas daquele corte, para a cena nova combinar
        com as outras.
      </span>
    </div>
  );
}

export function TrocaSozinha({
  ligada,
  salvando,
  onMudar,
}: {
  ligada: boolean;
  salvando: boolean;
  onMudar: (ligada: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-4 rounded-campo border border-fio p-3">
      <span className="grid min-w-0 flex-1 gap-0.5">
        <span className="text-sm font-semibold text-fg">Passar para a outra IA quando a escolhida parar</span>
        <span className="text-xs text-fg-2">
          No limite, suspensa, sem login ou não instalada. Vale para o que roda sozinho, e um aviso
          no topo diz qual fez e por quê. Clicando numa IA pelo nome, só ela atende.
        </span>
      </span>
      <Switch checked={ligada} disabled={salvando} onCheckedChange={onMudar} />
    </label>
  );
}

export function IaPorEtapa() {
  const queryClient = useQueryClient();
  const { notify } = useToast();
  const query = useIasPorEtapa();
  const aoSalvar = {
    onSuccess: async (gravado: Awaited<ReturnType<typeof settingsApi.obterIasPorEtapa>>) => {
      // Uma releitura que saiu antes de gravar traria a escolha antiga por cima desta.
      await queryClient.cancelQueries({ queryKey: CHAVE_IAS_POR_ETAPA });
      queryClient.setQueryData(CHAVE_IAS_POR_ETAPA, gravado);
      notify('IA atualizada.', { tone: 'success', title: 'IA de cada etapa' });
    },
    onError: () =>
      notify('Não foi possível salvar a IA.', { tone: 'error', title: 'IA de cada etapa' }),
  };
  const mutation = useMutation({ mutationFn: settingsApi.gravarIasPorEtapa, ...aoSalvar });
  const troca = useMutation({ mutationFn: settingsApi.gravarATroca, ...aoSalvar });
  const etapas = query.data?.etapas ?? [];
  const salvando = mutation.isPending || troca.isPending;
  const mudarTodas = (ia: 'claude' | 'gemini' | '') => mutation.mutate(todasCom(etapas, ia));

  return (
    <section className="grid gap-4 rounded-campo border border-fio bg-painel-solido p-5">
      <div className="grid gap-1">
        <h2 className="text-lg font-semibold text-fg">Qual IA faz cada etapa</h2>
        <p className="text-sm text-fg-2">
          A escolhida atende o que roda sozinho e vem destacada nos botões; a outra continua a um
          clique. A mudança vale a partir do próximo pedido: a live que já está em análise termina
          com o que começou.
        </p>
      </div>
      {query.isLoadingError ? (
        <p role="alert" className="text-sm text-fg-2">
          Não consegui ler as escolhas. Tento de novo em instantes.
        </p>
      ) : (
        <div role="group" aria-label="Mudar todas as etapas" className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-fg-2">Mudar todas:</span>
          <Button type="button" variant="secundario" size="pq" disabled={salvando || !etapas.length} onClick={() => mudarTodas('claude')}>
            Tudo no Claude
          </Button>
          <Button type="button" variant="secundario" size="pq" disabled={salvando || !etapas.length} onClick={() => mudarTodas('gemini')}>
            Tudo no Gemini
          </Button>
          <Button type="button" variant="fantasma" size="pq" disabled={salvando || !etapas.length} onClick={() => mudarTodas('')}>
            Voltar ao de fábrica
          </Button>
        </div>
      )}
      {porGrupo(etapas).map(({ grupo, etapas: doGrupo }) => (
        <div key={grupo}>
          <h3 className="text-xs font-bold tracking-[0.08em] text-fg-2">{grupo}</h3>
          <ul className="divide-y divide-fio">
            {doGrupo.map((etapa) => (
              <LinhaDaEtapa
                key={etapa.key}
                etapa={etapa}
                salvando={salvando}
                onEscolher={(valor) => mutation.mutate({ [etapa.key]: valor })}
              />
            ))}
          </ul>
        </div>
      ))}
      {query.data ? (
        <TrocaSozinha
          ligada={query.data.troca_sozinha}
          salvando={salvando}
          onMudar={(ligada) => troca.mutate(ligada)}
        />
      ) : null}
      <OQueNaoTemEscolha />
    </section>
  );
}
