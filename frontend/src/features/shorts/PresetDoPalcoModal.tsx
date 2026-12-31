import { useMemo, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import { Modal } from '@/components/ui/modal';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import type { PalcoShortPreset } from '@/types/presets';
import { DefinirPalcoModal } from './DefinirPalcoModal';
import { CAMPOS_DO_PALCO, mudancaDoPalco } from './aplicarPalco';
import { fotoDoPalco } from './fotoDoPalco';
import { confirmarSemJanela } from './janelasDoPalco';
import { DO_NIVEL, palcoQueVale } from './leiturasDosPadroes';
import { presetComPalco, useGuardarPresetDePalco, usePalcoDoPresetEmEdicao } from './palcoDoPreset';
import { shortsApi, type AtualizarShortBody, type PalcoPadrao, type ShortSugerido } from './shortsApi';
import { PALCO_KEY, usePalcoPadrao } from './useShortsDoCorte';
import { Icon } from '@/upgrade/Icon';

// D-594: criar e editar um PALCO a partir do menu de padrões do corte.
//
// "Hoje só tem a opção de escolher da lista, mas às vezes eu vou ter que criar."
// Criar existia — mas escondido: ajustar um trecho, abrir o "Definir o palco",
// descer até a seção 7 e salvar. E editar um preset era pior: aplicar num
// trecho, mexer, "regravar" — sujando o trecho no caminho.
//
// Aqui o mesmo editor trabalha sobre um RASCUNHO. O trecho em foco só empresta
// o quadro da live (os recortes são medidos sobre ele) e nada é gravado nele:
// cada clique muda o rascunho, e o backend desenha o plano que ele produziria
// sem tocar no banco — a mesma conta do render, servida pelo `simular`.

/** Os campos do trecho que descrevem o palco — os que o rascunho manda simular. */
const CAMPOS_DO_RASCUNHO = [...CAMPOS_DO_PALCO.map((campo) => campo.noTrecho), 'palco_preset', 'moldura'] as const;

/**
 * De onde o rascunho parte. Num preset, os recortes são os DELE: os do preset de recortes do
 * trecho emprestado apareceriam na prévia e ficariam fora do que se guarda.
 */
const partirDe = (base: ShortSugerido, origem: PresetCarregado | null): ShortSugerido =>
  origem ? { ...base, palco_preset: '', ...mudancaDoPalco(origem.id, origem.payload) } : base;

/** No trecho com preset de recortes, só o plano em dia sabe as janelas que se está vendo. */
const janelasConhecidas = (rascunho: ShortSugerido, plano: { data?: unknown; isFetching: boolean; isError: boolean }) =>
  !rascunho.palco_preset || (Boolean(plano.data) && !plano.isFetching && !plano.isError);

const FALTAM_AS_JANELAS = 'Espere o palco do trecho carregar: as janelas vêm dele.';
const FALTA_O_PALCO = 'Espere o palco do corte carregar: o nome, o @ e o contorno vêm dele.';
const PALCO_NAO_LIDO = 'O palco do corte não foi lido. Use "Tentar de novo": o nome, o @ e o contorno vêm dele.';

const fotoDosCampos = (short: ShortSugerido) => JSON.stringify(CAMPOS_DO_RASCUNHO.map((campo) => short[campo]));

/**
 * D-1208: o rodapé declara à caixa do palco que o preset tem o que perder: o nome, o
 * "usar como padrão", o palco do estilo ou o que se mexeu no trecho de empréstimo.
 */
function RodapeDoPreset(props: {
  nome: string;
  /** O "usar como padrão" mudou desde que o editor abriu. */
  padraoMexido: boolean;
  rascunho: ShortSugerido;
  base: ShortSugerido;
  origem: PresetCarregado | null;
  editando: PresetCarregado | null;
  palcoMexido: boolean;
  deTodos: string[];
  children: React.ReactNode;
}) {
  const { nome, padraoMexido, rascunho, base, origem, editando } = props;
  const partida = partirDe(base, origem);
  useAlteracaoPendente(
    nome !== (editando?.nome ?? '') ||
      padraoMexido ||
      props.palcoMexido ||
      fotoDosCampos(rascunho) !== fotoDosCampos(partida),
  );
  return (
    <div className="space-y-2">
      {props.children}
      <AvisoDoPalcoDeTodos deTodos={props.deTodos} />
    </div>
  );
}

interface Props {
  onClose: () => void;
  corteId: string;
  /** `null` = criar um preset novo, partindo do palco padrão atual. */
  presetId: string | null;
  /** O trecho que empresta o quadro. */
  base: ShortSugerido;
  fonte: { largura: number; altura: number };
  video: React.RefObject<HTMLVideoElement | null>;
  tempoAtualSeg: number;
}

interface PresetCarregado {
  id: string;
  nome: string;
  payload: Partial<PalcoShortPreset>;
}

/** Os níveis acima do corte que apontam para este preset (RN-81): editá-lo mexe em outros cortes. */
const deQuemEOPreset = (palco: PalcoPadrao | undefined, id: string) => [
  ...(palco?.da_live === id ? [DO_NIVEL.live] : []),
  ...(palco?.do_canal === id ? [DO_NIVEL.canal] : []),
];

export function PresetDoPalcoModal(props: Props) {
  const presets = useLayoutPresets({ tipo: 'palco_short' });
  const padrao = usePalcoPadrao(props.corteId);

  // O rascunho nasce do preset — ou, num preset novo, do padrão atual. Montar
  // o editor antes de os dois chegarem o faria nascer com o palco errado.
  const vale = palcoQueVale(padrao.data);
  const idDeOrigem = props.presetId ?? vale.id;
  const achado = (presets.data ?? []).find((p) => p.id === idDeOrigem);
  const esperando = presets.isLoading || padrao.isLoading;

  if (esperando || (props.presetId && !achado)) {
    return (
      <Modal open onClose={props.onClose} title="Palco do corte" size="sm">
        <p className="text-pequeno text-fg-3">
          {esperando ? 'Carregando o preset…' : 'Este preset não existe mais.'}
        </p>
      </Modal>
    );
  }

  const origem: PresetCarregado | null = achado
    ? {
        id: achado.id,
        nome: achado.nome,
        payload: achado.payload as unknown as Partial<PalcoShortPreset>,
      }
    : null;

  return (
    <EditorDoPresetDePalco
      key={props.presetId ?? 'novo'}
      {...props}
      origem={origem}
      editando={props.presetId ? origem : null}
      jaEhPadrao={props.presetId === padrao.data?.palco_padrao}
      herdado={vale.origem !== 'corte' && props.presetId === vale.id}
      deTodos={props.presetId ? deQuemEOPreset(padrao.data, props.presetId) : []}
    />
  );
}

interface PropsDoEditor extends Props {
  origem: PresetCarregado | null;
  editando: PresetCarregado | null;
  jaEhPadrao: boolean;
  /** O corte segue este preset sem o ter escolhido. */
  herdado: boolean;
  /** Os níveis acima do corte que usam este preset: "da live", "do canal". */
  deTodos: string[];
}

/** Editar o palco da live ou do canal mexe em cortes que não estão na tela. */
function AvisoDoPalcoDeTodos({ deTodos }: { deTodos: string[] }) {
  if (deTodos.length === 0) return null;
  return (
    <p className="text-micro leading-relaxed text-aviso">
      Este é o palco {deTodos.join(' e ')}: salvar ou apagar muda todos os cortes que o herdam. Para mudar só
      este corte, crie um palco novo.
    </p>
  );
}

function EditorDoPresetDePalco({
  onClose,
  corteId,
  base,
  fonte,
  video,
  tempoAtualSeg,
  origem,
  editando, jaEhPadrao, herdado, deTodos,
}: PropsDoEditor) {
  const [rascunho, setRascunho] = useState<ShortSugerido>(() => partirDe(base, origem));
  const [nome, setNome] = useState(editando?.nome ?? '');
  const [virarPadrao, setVirarPadrao] = useState(!herdado);

  const campos = useMemo(
    () => Object.fromEntries(CAMPOS_DO_RASCUNHO.map((campo) => [campo, rascunho[campo]])),
    [rascunho],
  );

  // `keepPreviousData`: entre um clique e a resposta, a prévia segue com o último plano.
  const plano = useQuery({
    queryKey: [...PALCO_KEY, 'rascunho', base.id, campos],
    queryFn: () => shortsApi.simularPalco(base.id, {}, campos),
    placeholderData: keepPreviousData,
  });

  // D-960: o palco do estilo (nome, @, cabeçalho, legenda) também é do preset.
  const palco = usePalcoDoPresetEmEdicao(corteId, origem?.payload);
  const { gravando, erro, apagando, salvar, apagar } = useGuardarPresetDePalco({ corteId, editando, jaEhPadrao, onClose });
  const fotoPronta = janelasConhecidas(rascunho, plano) && !palco.semLeitura;
  const guardar = () => {
    const foto = fotoDoPalco(rascunho, undefined, plano.data?.regioes);
    if (confirmarSemJanela(foto, { plano: plano.data, anterior: editando?.payload }))
      void salvar(nome, presetComPalco(foto, palco.estilo, palco.paraPreset()), virarPadrao);
  };

  const rodape = (
    <RodapeDoPreset {...{ nome, rascunho, base, origem, editando, deTodos }} padraoMexido={virarPadrao === herdado} palcoMexido={palco.editado}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Input name="nome"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
          aria-label="Nome do preset de palco"
          placeholder="ex.: rosto cheio com a textura do canal"
          className="h-8 max-w-[260px] text-pequeno"
        />
        <Button variant="secundario"
          size="pq" disabled={!nome.trim() || gravando || !fotoPronta} title={palco.semLeitura ? (palco.ilegivel ? PALCO_NAO_LIDO : FALTA_O_PALCO) : fotoPronta ? undefined : FALTAM_AS_JANELAS}
          onClick={guardar}
        >
          {gravando ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="save" />}
          {editando ? 'Salvar alterações' : 'Criar preset'}
        </Button>
        {editando && (
          <Button size="pq" variant="fantasma" disabled={apagando} onClick={apagar}>
            <Icon name="trash-2" />
            apagar
          </Button>
        )}
      </div>
      <label className="flex items-center gap-1.5 text-micro text-fg-3">
        <input name="virar_padrao"
          type="checkbox"
          checked={virarPadrao}
          onChange={(e) => setVirarPadrao(e.target.checked)}
        />
        usar como palco padrão deste corte
      </label>
      <p className="text-micro leading-relaxed text-fg-2">
        Nada disto é gravado no trecho #{base.numero}: ele só empresta o quadro da live para a
        prévia e para os recortes.
      </p>
      {erro && <p className="text-micro text-aviso">{erro}</p>}
    </RodapeDoPreset>
  );

  return (
    <DefinirPalcoModal
      open
      onClose={onClose}
      short={rascunho}
      corteId={corteId}
      plano={plano.data ?? null} leitura={plano}
      fonte={fonte}
      video={video}
      ocupado={gravando}
      tempoAtualSeg={tempoAtualSeg}
      onAplicar={(mudanca: AtualizarShortBody) => setRascunho((atual) => ({ ...atual, ...mudanca }))}
      rascunho={{
        campos,
        titulo: editando
          ? `Editar o palco "${editando.nome}"${deTodos.length > 0 ? ` — ${deTodos.join(' e ')}` : ''}`
          : origem
            ? `Novo palco — partindo de "${origem.nome}"`
            : 'Novo palco para o corte',
        rodape,
        palco,
      }}
    />
  );
}
