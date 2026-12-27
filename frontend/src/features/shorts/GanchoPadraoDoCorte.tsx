import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api, dados } from '@/shared/api';
import { AcaoDoPadrao, AmostraDaCor, FazerTodosSeguirem, LinhaDoPadrao, SELECT_DO_PADRAO } from './LinhaDoPadrao';
import { resumoDoGancho } from './resumoDosPadroes';
import {
  shortsDoCorteKey,
  useDefinirGanchoPadrao,
  useGanchoPadrao,
  useSeguirGanchoPadrao,
} from './useShortsDoCorte';
import { comOEscolhido, GANCHO_DO_CANAL_KEY, oQueFalta, URL_DO_GANCHO_DO_CANAL, useGanchoDoCanal } from './leiturasDosPadroes';
import { gravacaoKey, relerJuntas, useEscolhaEmGravacao } from './trocarPadrao';
import { Icon, ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import { ErroDoPadrao } from './ErroDoPadrao';

// D-594: o gancho que vale para TODOS os shorts deste corte.
//
// "A opção de definir qual o padrão do gancho, bem como cor, tipo de fonte etc.
// Tem que ser no mesmo estilo do palco. Deixar criar preset, dar nome, editar.
// Até porque isso em geral é aplicado a todos."
//
// Mesmo desenho do `PalcoPadraoDoCorte`, e de propósito: são duas perguntas
// irmãs ("como a tela monta" e "como o letreiro aparece"), e o operador que
// aprendeu uma não deveria reaprender a outra.
//
// O aviso de "customizados" existe por uma herança do passado: até a D-594,
// gravar o gancho num trecho carimbava o véu e os 2,5s nele — e um trecho
// carimbado não segue padrão nenhum. Sem o aviso, escolher um preset aqui
// pareceria não fazer nada justamente nos trechos que já tinham gancho.
//
// D-901: um degrau acima, o padrão do CANAL. "Toda vez eu tenho que escolher
// qual modelo do gancho" — agora o corte que não escolhe o seu (a opção vazia
// do select) herda o do canal, e a estrela marca qual é. A herança é resolvida
// no backend, na leitura: trocar o do canal muda todo corte que não escolheu.

/** Muda o padrão do canal: o gancho RESOLVIDO de todo corte que herda muda junto. */
function useEscolherGanchoDoCanal(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: gravacaoKey(corteId, 'gancho', 'canal'),
    mutationFn: (presetId: string) => dados(api.PUT(URL_DO_GANCHO_DO_CANAL, { body: { preset_id: presetId } })),
    onSuccess: (_resposta, presetId) => {
      qc.setQueryData(GANCHO_DO_CANAL_KEY, presetId);
      // O prefixo de `ganchoPadraoKey`: o padrão resolvido de TODO corte aberto.
      const resolvidos = ['shorts', 'gancho-padrao'];
      return relerJuntas(qc, GANCHO_DO_CANAL_KEY, resolvidos, shortsDoCorteKey(corteId));
    },
  });
}

interface Props {
  corteId: string;
  /** `null` = criar um preset novo. */
  onEditar: (presetId: string | null) => void;
}

export function GanchoPadraoDoCorte({ corteId, onEditar }: Props) {
  const padrao = useGanchoPadrao(corteId);
  const definir = useDefinirGanchoPadrao(corteId);
  const seguir = useSeguirGanchoPadrao(corteId);
  const doCanal = useGanchoDoCanal();
  const escolherDoCanal = useEscolherGanchoDoCanal(corteId);

  const gravandoDoCorte = useEscolhaEmGravacao(corteId, 'gancho', 'padrao');
  const gravandoDoCanal = useEscolhaEmGravacao(corteId, 'gancho', 'canal');

  if (!padrao.data) return null;

  const escolhido = gravandoDoCorte ?? padrao.data.gancho_padrao;
  const canal = gravandoDoCanal ?? doCanal.data ?? '';
  // O que vale no corte: o dele, ou o do canal quando ele segue o canal.
  const efetivo = escolhido || canal;
  const ehDoCanal = Boolean(efetivo) && efetivo === canal;
  const disponiveis = comOEscolhido(padrao.data.disponiveis, escolhido);
  const nomeDoCanal = disponiveis.find((p) => p.id === canal)?.nome;
  const customizados = padrao.data.customizados;

  const fazerTodosSeguirem = () => {
    const pergunta =
      `${customizados} ${customizados === 1 ? 'trecho tem' : 'trechos têm'} cor, destaque ou ` +
      'duração próprios. Eles passam a seguir o gancho padrão do corte — o TEXTO de cada ' +
      'gancho continua como está. Continuar?';
    if (confirm(pergunta)) seguir.mutate();
  };

  const vale = padrao.data.nome ? padrao.data.payload : null;
  // A aparência que vale quem resolve é o servidor: até ele responder, a linha não a inventa.
  const trocando = gravandoDoCorte !== undefined || gravandoDoCanal !== undefined;
  // Sem a leitura do canal, não dá para dizer que ele não tem padrão.
  const faltaOCanal = oQueFalta(doCanal);
  const herdaDoCanal = Boolean(efetivo || padrao.data.nome);

  return (
    <LinhaDoPadrao
      icone="type"
      rotulo="Gancho"
      escolha={
        <select name="gancho_padrao"
          aria-label="Gancho padrão deste corte — cor, destaque, fonte, tamanho e duração"
          value={escolhido}
          disabled={gravandoDoCorte !== undefined}
          onChange={(e) => definir.mutate(e.target.value)}
          className={SELECT_DO_PADRAO}
        >
          <option value="">{nomeDoCanal ? `padrão do canal (${nomeDoCanal})` : faltaOCanal ? 'padrão do canal' : 'cada trecho decide'}</option>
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
            icone={<Icon name="star" className={ehDoCanal ? 'fill-current text-iris' : undefined} />}
            nome="Usar como gancho padrão do canal"
            aria-pressed={ehDoCanal}
            impedimento={gravandoDoCanal !== undefined ? 'Salvando…' : faltaOCanal ? `Gancho do canal: ${faltaOCanal}` : efetivo ? undefined : 'Escolha um gancho para torná-lo o do canal.'}
            dica={
              ehDoCanal
                ? 'É o gancho padrão do canal — clique para o canal deixar de ter padrão.'
                : 'Todo corte que não escolher o próprio gancho passa a usar este.'
            }
            onClick={() => escolherDoCanal.mutate(ehDoCanal ? '' : efetivo)}
          />
          <AcaoDoPadrao
            icone={<Icon name={ICONE_DO_CONCEITO.editar} />}
            nome="Editar o gancho padrão"
            impedimento={efetivo ? undefined : faltaOCanal ? `Gancho do canal: ${faltaOCanal}` : 'Escolha um gancho para editar.'}
            onClick={() => onEditar(efetivo)}
          />
          <AcaoDoPadrao icone={<Icon name="plus" />} nome="Criar um gancho novo" onClick={() => onEditar(null)} />
        </>
      }
      resumo={
        trocando ? 'aplicando…' : padrao.isError ? 'não consegui ler como ele está' : <>
          {vale?.cor && <AmostraDaCor cor={vale.cor} />}
          {resumoDoGancho(vale)}
        </>
      }
      origem={escolhido ? 'escolhido neste corte' : herdaDoCanal ? 'do canal' : 'o de sempre'}
    >
      {efetivo && <FazerTodosSeguirem oQue="o gancho" quantos={customizados} gravando={seguir.isPending} onSeguir={fazerTodosSeguirem} />}
      <ErroDoPadrao corteId={corteId} linha="gancho" />
    </LinhaDoPadrao>
  );
}
