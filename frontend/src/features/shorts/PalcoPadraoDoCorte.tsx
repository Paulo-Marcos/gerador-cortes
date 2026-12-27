import { useIsMutating, useQueryClient } from '@tanstack/react-query';
import { PALCO_DO_ESCOPO_KEY, useLayoutPresetsDoEstilo } from '@/features/channels/palcoDoEscopo';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import type { LayoutPreset } from '@/types/presets';
import { AcaoDoPadrao, FazerTodosSeguirem, LinhaDoPadrao, SELECT_DO_PADRAO } from './LinhaDoPadrao';
import { opcoesDoPalcoPadrao, useLevarPalcoDoPresetAoCorte } from './palcoDoPreset';
import { origemDasJanelas, SEM_TRECHO } from './resumoDosPadroes';
import {
  useArranjosDePalco,
  useDefinirPalcoPadrao,
  usePalcoDoCorte,
  useSeguirPalcoPadrao,
} from './useShortsDoCorte';
import { Icon, ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import type { PalcoPadrao } from './shortsApi';
import { ErroDoPadrao } from './ErroDoPadrao';
import { AjustesPorCimaDoPalco } from './AjustesPorCimaDoPalco';
import { comOEscolhido, deQuemHerda, DO_NIVEL, oEscolhidoNaLista, oQueFalta, palcoQueVale, usePalcoNaTela } from './leiturasDosPadroes';
import { PalcoDaLiveEDoCanal } from './PalcoDaLiveEDoCanal';
import { PalcoNaoLevado } from './PalcoNaoLevado';
import { palcoLevadoKey } from './trocarPadrao';

// D-570: o palco que vale para TODOS os shorts deste corte.
//
// "Tem que ter uma definição que atinja todos os cortes por default, e daí eu
// posso customizar cada um. Hoje o que aparece é o RECORTES, e isso está
// errado — o que tem que aparecer para todos é o PALCO."
//
// Estava errado mesmo, e por uma razão que o código explica: o RECORTES ocupava
// este lugar porque era o único ajuste de corte inteiro que existia. Ele
// responde DE ONDE VEM cada janela (onde estão a pessoa e a tela dentro do
// quadro do OBS) — infraestrutura, resolvida quase sempre pelas regiões já
// marcadas no editor do horizontal. O operador raramente precisa tocá-lo, e
// mesmo assim era a primeira pergunta da tela.
//
// O PALCO é a decisão que ele repete a cada trecho: como a tela monta, que
// tamanho, que textura, que legenda. Essa é que merecia o lugar.
//
// D-585: e a APARÊNCIA DO GANCHO entrou no pacote, pela mesma lógica. Ela
// nascera por-short (D-581), e a pergunta que expôs o erro foi direta: "tem
// algum lugar onde eu configure o padrão de todos os shorts do corte?". Não
// tinha — e escolher amarelo-com-caixa custava repetir a escolha em cada um dos
// oito trechos que um corte rende. O TEXTO do gancho continua por trecho: cada
// short promete uma coisa.
//
// A herança é VIVA: trocar aqui reflete na hora em todo short que ninguém
// customizou, e não encosta nos customizados. Nada é copiado — quem resolve é
// a leitura, no `com_palco_do_corte`.

//
// RN-81: e o corte que não escolhe herda o palco da live, senão o do canal. A opção vazia do
// select é essa herança, e diz de quem é; nada do palco herdado é gravado no corte.
//
// D-594: e o palco ganhou "editar" e "novo" aqui mesmo. Escolher da lista não
// bastava — "às vezes eu vou ter que criar". O editor abre sobre um rascunho,
// com o trecho em foco emprestando o quadro (`PresetDoPalcoModal`).

interface Props {
  corteId: string;
  /** Sem trecho não há quadro da live para montar um palco em cima. */
  podeEditar: boolean;
  /** `null` = criar um preset novo. */
  onEditar: (presetId: string | null) => void;
}

/** Voltar a herdar solta o palco gravado no corte; pergunta só se há nele algo feito à mão. */
function confirmarPerdaDosAjustes({ ajustes_a_mao: ajustes = [], herda }: PalcoPadrao) {
  if (ajustes.length === 0) return true;
  const passaAValer = herda?.origem ? `o palco ${DO_NIVEL[herda.origem]} (${herda.nome})` : 'o automático de cada trecho';
  return confirm(
    `Este corte tem ajustes feitos à mão no palco: ${ajustes.join(', ')}. ` +
      `Eles saem, e passa a valer ${passaAValer}. Continuar?`,
  );
}

/** A escolha do corte, com o palco do preset indo junto; `''` volta a herdar. */
function useEscolherPalcoDoCorte(corteId: string, doEstilo: LayoutPreset[], padrao: PalcoPadrao | undefined) {
  const qc = useQueryClient();
  const levar = useLevarPalcoDoPresetAoCorte(corteId);
  // Voltar a herdar com o palco ainda a caminho do corte o deixaria preso lá.
  const levando = useIsMutating({ mutationKey: palcoLevadoKey(corteId) }) > 0;
  const definir = useDefinirPalcoPadrao(corteId, (id) => {
    levar(doEstilo.find((preset) => preset.id === id)?.payload);
    // O nome, o @ e o contorno também mudam de dono, mesmo quando nada é levado.
    void qc.invalidateQueries({ queryKey: PALCO_DO_ESCOPO_KEY });
  });
  const escolher = (id: string) => {
    if (id || !padrao || confirmarPerdaDosAjustes(padrao)) definir.mutate(id);
  };
  return { escolher, levando };
}

export function PalcoPadraoDoCorte({ corteId, podeEditar, onEditar }: Props) {
  const { palco: padrao, gravando } = usePalcoNaTela(corteId);
  const seguir = useSeguirPalcoPadrao(corteId);
  // D-960: só os palcos do estilo ativo, e escolher um leva o palco dele ao corte.
  const doEstilo = useLayoutPresetsDoEstilo({ tipo: 'palco_short' }).data;
  const presets = useLayoutPresets({ tipo: 'palco_short' });
  const arranjos = useArranjosDePalco(corteId);
  const recortes = usePalcoDoCorte(corteId);
  const { escolher, levando } = useEscolherPalcoDoCorte(corteId, doEstilo, padrao);

  if (!padrao) return null;

  const escolhido = padrao.palco_padrao;
  const vale = palcoQueVale(padrao);
  const herda = padrao.herda;
  // Sem a lista não se sabe o estilo de cada palco: o escolhido não vira "outro estilo" por isso.
  const opcoes = presets.data
    ? opcoesDoPalcoPadrao(padrao.disponiveis, doEstilo, escolhido)
    : padrao.disponiveis.filter((preset) => preset.id === escolhido);
  const naLista = oEscolhidoNaLista(presets, vale.id, padrao.disponiveis);
  const disponiveis = comOEscolhido(opcoes, escolhido, naLista.data?.nome);
  const customizados = padrao.customizados;

  // Aplicar um palco num trecho COPIA os valores (D-552): o trecho parece
  // seguir o padrão, mas congelou. Sem este aviso, trocar o padrão "não muda
  // nada" justamente nele — a mesma armadilha que o gancho já resolveu assim.
  const fazerTodosSeguirem = () => {
    const pergunta =
      `${customizados} ${customizados === 1 ? 'trecho tem' : 'trechos têm'} palco próprio ` +
      '(arranjo, janelas, textura ou legenda). Eles passam a seguir o palco padrão do corte — ' +
      'bordas e gancho continuam como estão. Continuar?';
    if (confirm(pergunta)) seguir.mutate();
  };

  const doPreset = naLista.data?.payload as { arranjo?: string; recortes?: object } | undefined;
  const arranjo = arranjos.data?.arranjos.find((a) => a.chave === doPreset?.arranjo)?.nome;
  const temRecortes = Object.keys(doPreset?.recortes ?? {}).length > 0;
  // Só o que decide a frase: o palco que não escolhe arranjo não espera a lista deles.
  const falta = oQueFalta(
    ...(vale.id ? [naLista] : []),
    ...(doPreset?.arranjo ? [arranjos] : []),
    ...(temRecortes ? [] : [recortes]),
  );
  const impedimento = podeEditar ? undefined : SEM_TRECHO;

  const dono = deQuemHerda(vale);
  const deOnde = dono ? `palco ${dono}` : vale.id && 'escolhido neste corte';

  return (
    <LinhaDoPadrao
      icone="layout-template"
      rotulo="Palco"
      escolha={
        <select name="palco_padrao"
          aria-label="Palco padrão deste corte — vale também para a legenda"
          value={escolhido}
          disabled={gravando || levando}
          onChange={(e) => escolher(e.target.value)}
          className={SELECT_DO_PADRAO}
        >
          {/* "cada trecho decide" e não "nenhum": sem padrão o short não fica sem
              palco — ele cai no automático, que é o que sempre foi. */}
          <option value="">{herda?.origem ? `padrão ${DO_NIVEL[herda.origem]} (${herda.nome})` : 'cada trecho decide'}</option>
          {disponiveis.map((preset) => (
            <option key={preset.id} value={preset.id}>
              {preset.nome}
            </option>
          ))}
        </select>
      }
      acoes={
        <>
          <AcaoDoPadrao
            icone={<Icon name={ICONE_DO_CONCEITO.editar} />}
            nome="Editar o palco padrão"
            impedimento={impedimento ?? (vale.id ? undefined : 'Escolha um palco para editar.')}
            dica={dono ? `Editar o palco ${dono}: muda todos os cortes que o herdam` : undefined}
            onClick={() => onEditar(vale.id)}
          />
          <AcaoDoPadrao icone={<Icon name="plus" />} nome="Criar um palco novo" impedimento={impedimento} onClick={() => onEditar(null)} />
        </>
      }
      resumo={naLista.sumiu ? 'este palco não existe mais: escolha outro' : falta ?? arranjo ?? 'o app monta pelo que há no quadro'}
      origem={falta ? undefined : [origemDasJanelas(doPreset?.recortes, recortes.data?.origem), deOnde].filter(Boolean).join(' · ')}
    >
      {vale.id && <FazerTodosSeguirem oQue="o palco" quantos={customizados} gravando={seguir.isPending} onSeguir={fazerTodosSeguirem} />}
      <ErroDoPadrao corteId={corteId} linha="palco" />
      <PalcoNaoLevado corteId={corteId} />
      <AjustesPorCimaDoPalco corteId={corteId} palco={padrao} />
      <PalcoDaLiveEDoCanal corteId={corteId} palco={padrao} />
    </LinhaDoPadrao>
  );
}
