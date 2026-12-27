import { useLayoutPresetsDoEstilo } from '@/features/channels/palcoDoEscopo';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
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
import { ErroDoPadrao } from './ErroDoPadrao';
import { comOEscolhido, oEscolhidoNaLista, oQueFalta, usePalcoNaTela } from './leiturasDosPadroes';
import { PalcoNaoLevado } from './PalcoNaoLevado';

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

export function PalcoPadraoDoCorte({ corteId, podeEditar, onEditar }: Props) {
  const { palco: padrao, gravando } = usePalcoNaTela(corteId);
  const seguir = useSeguirPalcoPadrao(corteId);
  // D-960: só os palcos do estilo ativo, e escolher um leva o palco dele ao corte.
  const doEstilo = useLayoutPresetsDoEstilo({ tipo: 'palco_short' }).data;
  const presets = useLayoutPresets({ tipo: 'palco_short' });
  const arranjos = useArranjosDePalco(corteId);
  const recortes = usePalcoDoCorte(corteId);
  const levar = useLevarPalcoDoPresetAoCorte(corteId);
  const definir = useDefinirPalcoPadrao(corteId, (id) =>
    levar(doEstilo.find((preset) => preset.id === id)?.payload),
  );

  if (!padrao) return null;

  const escolhido = padrao.palco_padrao;
  // Sem a lista não se sabe o estilo de cada palco: o escolhido não vira "outro estilo" por isso.
  const opcoes = presets.data
    ? opcoesDoPalcoPadrao(padrao.disponiveis, doEstilo, escolhido)
    : padrao.disponiveis.filter((preset) => preset.id === escolhido);
  const naLista = oEscolhidoNaLista(presets, escolhido, padrao.disponiveis);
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
    ...(escolhido ? [naLista] : []),
    ...(doPreset?.arranjo ? [arranjos] : []),
    ...(temRecortes ? [] : [recortes]),
  );
  const impedimento = podeEditar ? undefined : SEM_TRECHO;

  return (
    <LinhaDoPadrao
      icone="layout-template"
      rotulo="Palco"
      escolha={
        <select name="palco_padrao"
          aria-label="Palco padrão deste corte — vale também para a legenda"
          value={escolhido}
          disabled={gravando}
          onChange={(e) => definir.mutate(e.target.value)}
          className={SELECT_DO_PADRAO}
        >
          {/* "cada trecho decide" e não "nenhum": sem padrão o short não fica sem
              palco — ele cai no automático, que é o que sempre foi. */}
          <option value="">cada trecho decide</option>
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
            impedimento={impedimento ?? (escolhido ? undefined : 'Escolha um palco para editar.')}
            onClick={() => onEditar(escolhido)}
          />
          <AcaoDoPadrao icone={<Icon name="plus" />} nome="Criar um palco novo" impedimento={impedimento} onClick={() => onEditar(null)} />
        </>
      }
      resumo={naLista.sumiu ? 'este palco não existe mais: escolha outro' : falta ?? arranjo ?? 'o app monta pelo que há no quadro'}
      origem={falta ? undefined : origemDasJanelas(doPreset?.recortes, recortes.data?.origem)}
    >
      {escolhido && <FazerTodosSeguirem oQue="o palco" quantos={customizados} gravando={seguir.isPending} onSeguir={fazerTodosSeguirem} />}
      <ErroDoPadrao corteId={corteId} linha="palco" />
      <PalcoNaoLevado corteId={corteId} />
    </LinhaDoPadrao>
  );
}
