import { useState, type RefObject } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Modal } from '@/components/ui/modal';
import { cn } from '@/lib/utils';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import type { GanchoShortPreset } from '@/types/presets';
import {
  CORES_DO_GANCHO,
  DURACAO_MAX_SEG,
  DURACAO_MIN_SEG,
  DURACAO_PASSO_SEG,
  duracaoEfetiva,
  REALCES_DO_GANCHO,
  realceValido,
  TAMANHO_MAX,
  TAMANHO_MIN,
  TAMANHO_PASSO,
  tamanhoEfetivo,
  LARGURA_MAX,
  LARGURA_MIN,
  LARGURA_PASSO,
  lugarEfetivo,
  type LugarDoGancho,
} from './ganchoDoShort';
import { GanchoPrevia } from './GanchoPrevia';
import { LegendaDoCanal } from './LegendaPrevia';
import { AmostrasDeFonte } from './AmostrasDeFonte';
import { lugarDaLegenda } from './previaLegenda';
import { PalcoPrevia } from './PalcoPrevia';
import type { PalavraTranscrita, PlanoDesenhavel, ShortSugerido } from './shortsApi';
import { useGuardarPresetPadrao } from './useShortsDoCorte';
import { Icon } from '@/upgrade/Icon';
import type { CSSProperties } from 'react';

// D-594: onde a APARÊNCIA do gancho vira um preset com nome.
//
// O `GanchoModal` continua sendo onde se escreve o TEXTO de um trecho — cada
// short promete uma coisa. Aqui mora o que se repete nos oito trechos de um
// corte: cor, destaque, fonte, tamanho e duração. Separar os dois é o que evita
// o operador escolher "amarelo com caixa" oito vezes.
//
// A prévia usa o gancho do trecho em foco quando ele tem um; senão, uma frase de
// amostra. O que se julga aqui é a aparência, e ela só se julga com texto.

const TEXTO_DE_AMOSTRA = 'ninguém te conta isso sobre juros';
const INSTANTE_DA_PREVIA_SEG = 0.5;

interface Props {
  onClose: () => void;
  corteId: string;
  /** `null` = criar um preset novo. */
  presetId: string | null;
  /** O trecho em foco — empresta o texto e o quadro para a prévia. */
  amostra: ShortSugerido | undefined;
  plano: PlanoDesenhavel | null;
  video: RefObject<HTMLVideoElement | null>;
  palavras: PalavraTranscrita[];
}

type AparenciaNoEditor = {
  nome: string;
  cor: string;
  realce: string;
  fonte: string;
  tamanho: number;
  duracao: number;
  lugar: LugarDoGancho;
  virarPadrao: boolean;
};

/** O que o editor mostra ao abrir sobre este preset (D-594: ausente é o padrão). */
function aparenciaAoAbrir(preset: PresetCarregado | null): AparenciaNoEditor {
  const inicial = preset?.payload ?? {};
  return {
    nome: preset?.nome ?? '',
    cor: inicial.cor ?? '',
    realce: realceValido(inicial.realce),
    fonte: inicial.fonte ?? '',
    tamanho: tamanhoEfetivo(inicial.tamanho),
    duracao: duracaoEfetiva(inicial.duracao),
    lugar: lugarEfetivo(inicial, null),
    virarPadrao: true,
  };
}

/** D-1208: o operador mexeu em algo que só o "Salvar" do preset leva. */
function presetDoGanchoMudou(preset: PresetCarregado | null, agora: AparenciaNoEditor) {
  return JSON.stringify(agora) !== JSON.stringify(aparenciaAoAbrir(preset));
}

interface PresetCarregado {
  id: string;
  nome: string;
  payload: Partial<GanchoShortPreset>;
}

export function PresetDoGanchoModal(props: Props) {
  const presets = useLayoutPresets({ tipo: 'gancho_short' });
  const achado = props.presetId
    ? (presets.data ?? []).find((p) => p.id === props.presetId)
    : undefined;

  // O estado do editor nasce do preset; montá-lo antes de a lista chegar o
  // faria nascer vazio e ignorar o preset quando ele aparecesse.
  if (props.presetId && !achado) {
    return (
      <Modal open onClose={props.onClose} title="Editar o gancho padrão" size="sm">
        <p className="text-pequeno text-fg-3">
          {presets.isLoading ? 'Carregando o preset…' : 'Este preset não existe mais.'}
        </p>
      </Modal>
    );
  }

  const preset: PresetCarregado | null = achado
    ? {
        id: achado.id,
        nome: achado.nome,
        payload: achado.payload as unknown as Partial<GanchoShortPreset>,
      }
    : null;

  return <EditorDoPresetDeGancho key={props.presetId ?? 'novo'} {...props} preset={preset} />;
}

function EditorDoPresetDeGancho({
  onClose,
  corteId,
  preset,
  amostra,
  plano,
  video,
  palavras,
}: Props & { preset: PresetCarregado | null }) {
  const inicial = preset?.payload ?? {};
  const [nome, setNome] = useState(preset?.nome ?? '');
  const [cor, setCor] = useState(inicial.cor ?? '');
  const [realce, setRealce] = useState(() => realceValido(inicial.realce));
  const [fonte, setFonte] = useState(inicial.fonte ?? '');
  const [tamanho, setTamanho] = useState(() => tamanhoEfetivo(inicial.tamanho));
  const [duracao, setDuracao] = useState(() => duracaoEfetiva(inicial.duracao));
  // D-600: o preset guarda o lugar PADRÃO do corte. O estado nasce resolvido
  // (o preset antigo não tem os campos e cai no ponto fixo de sempre) porque
  // aqui, ao contrário do modal do trecho, não há herança acima para preservar
  // — este É o padrão, e o que ele mostra é o que ele vai gravar.
  const [lugar, setLugar] = useState<LugarDoGancho>(() => lugarEfetivo(inicial, null));
  // Quem abre o editor pelo menu de padrões quer, quase sempre, o resultado
  // valendo para o corte. Desmarcar é a exceção.
  const [virarPadrao, setVirarPadrao] = useState(true);

  const { gravando, erro, apagando, salvar, apagar } = useGuardarPresetPadrao({
    tipo: 'gancho_short',
    corteId,
    editando: preset,
    onClose,
  });

  const inicio = amostra?.inicio_seg ?? 0;
  const fim = amostra?.fim_seg ?? 30;
  const tempoDaPrevia = inicio + INSTANTE_DA_PREVIA_SEG;

  const sobreposicoes = (
    <>
      <GanchoPrevia
        texto={amostra?.gancho_tela?.trim() || TEXTO_DE_AMOSTRA}
        ateSeg={duracao}
        inicioSeg={inicio}
        fimSeg={fim}
        tempoAtualSeg={tempoDaPrevia}
        cor={cor}
        realce={realce}
        fonte={fonte}
        tamanho={tamanho}
        lugar={lugar}
        onMover={setLugar}
      />
      {amostra && palavras.length > 0 && (
        <LegendaDoCanal
          palavras={palavras}
          inicioSeg={inicio}
          fimSeg={fim}
          tempoAtualSeg={tempoDaPrevia}
          cor={amostra.legenda_cor || plano?.legenda_cor}
          fonte={amostra.legenda_fonte || plano?.legenda_fonte}
          segmentos={amostra.segmentos}
          // D-605: no lugar dela, para o gancho ser posicionado sabendo onde a
          // legenda está de verdade neste trecho.
          lugar={lugarDaLegenda(
            { x: plano?.legenda_x, y: plano?.legenda_y, largura: plano?.legenda_largura },
            amostra,
          )}
        />
      )}
    </>
  );

  return (
    <Modal
      open pendente={presetDoGanchoMudou(preset, { nome, cor, realce, fonte, tamanho, duracao, lugar, virarPadrao })}
      onClose={onClose}
      title={preset ? `Editar o gancho "${preset.nome}"` : 'Novo gancho para o corte'}
      size="2xl"
    >
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_260px]">
        <div className="space-y-4">
          <Campo titulo="Cor">
            <div className="flex flex-wrap items-center gap-1.5">
              {CORES_DO_GANCHO.map((opcao) => (
                <button
                  key={opcao.hex || 'branco'}
                  type="button"
                  title={opcao.nome}
                  aria-label={opcao.nome}
                  aria-pressed={cor === opcao.hex}
                  onClick={() => setCor(opcao.hex)}
                  className={cn(
                    'h-7 w-7 rounded-ladrilho border-2 bg-[color:var(--cor)] transition-transform',
                    cor === opcao.hex
                      ? 'scale-110 border-iris'
                      : 'border-fio-2 hover:border-fg-3',
                  )}
                  style={{ '--cor': opcao.hex || '#ffffff' } as CSSProperties}
                />
              ))}
              {/* A paleta cobre o comum; o seletor livre é para a cor do canal
                  que não está nela. O backend normaliza o hex de qualquer um. */}
              <input name="cor"
                type="color"
                aria-label="Outra cor"
                title="Outra cor"
                value={cor || '#ffffff'}
                onChange={(e) => setCor(e.target.value)}
                className="h-7 w-9 cursor-pointer rounded-ladrilho border border-fio-2 bg-transparent"
              />
            </div>
          </Campo>

          <Campo titulo="Destaque">
            <div className="grid gap-1">
              {REALCES_DO_GANCHO.map((opcao) => (
                <button
                  key={opcao.id}
                  type="button"
                  aria-pressed={realce === opcao.id}
                  onClick={() => setRealce(opcao.id)}
                  className={cn(
                    'flex items-baseline gap-2 rounded-ladrilho border px-2 py-1.5 text-left transition-colors',
                    realce === opcao.id
                      ? 'border-iris bg-iris-suave'
                      : 'border-fio hover:bg-poco',
                  )}
                >
                  <span className="flex-none text-pequeno font-semibold">{opcao.nome}</span>
                  <span className="text-micro leading-snug text-fg-2">
                    {opcao.nota}
                  </span>
                </button>
              ))}
            </div>
          </Campo>

          <Campo titulo="Fonte">
            {/* Cada opção desenhada na própria fonte, pelo motivo da legenda
                (D-563): a diferença entre elas é inteiramente visual. */}
            <AmostrasDeFonte
              valor={fonte}
              onEscolher={setFonte}
              rotulo="Fonte do gancho"
              classeDaEscolhida="border-iris bg-iris-suave"
            />
          </Campo>

          <div className="grid gap-4 sm:grid-cols-2">
            <Campo titulo="Tamanho">
              <Passo
                rotulo={`${Math.round(tamanho * 100)}%`}
                menos={() => setTamanho((v) => tamanhoEfetivo(v - TAMANHO_PASSO))}
                mais={() => setTamanho((v) => tamanhoEfetivo(v + TAMANHO_PASSO))}
                noMinimo={tamanho <= TAMANHO_MIN}
                noMaximo={tamanho >= TAMANHO_MAX}
                nome="o tamanho"
              />
            </Campo>
            <Campo titulo="Tempo em tela">
              <Passo
                rotulo={`${duracao.toFixed(1)}s`}
                menos={() => setDuracao((v) => duracaoEfetiva(v - DURACAO_PASSO_SEG))}
                mais={() => setDuracao((v) => duracaoEfetiva(v + DURACAO_PASSO_SEG))}
                noMinimo={duracao <= DURACAO_MIN_SEG}
                noMaximo={duracao >= DURACAO_MAX_SEG}
                nome="o tempo em tela"
              />
            </Campo>
          </div>

          {/* D-600: o lugar que todos os trechos do corte herdam. O gesto é
              arrastar na prévia ao lado; aqui fica a largura, que não tem alça,
              e o par de números, que é o que dá para repetir noutro preset. */}
          <Campo titulo="Onde ele fica">
            <div className="space-y-1.5">
              <Passo
                rotulo={`${Math.round(lugar.largura)}% de largura`}
                menos={() =>
                  setLugar((v) => ({
                    ...v,
                    largura: Math.max(LARGURA_MIN, v.largura - LARGURA_PASSO),
                  }))
                }
                mais={() =>
                  setLugar((v) => ({
                    ...v,
                    largura: Math.min(LARGURA_MAX, v.largura + LARGURA_PASSO),
                  }))
                }
                noMinimo={lugar.largura <= LARGURA_MIN}
                noMaximo={lugar.largura >= LARGURA_MAX}
                nome="a largura da caixa"
              />
              <p className="text-micro leading-relaxed text-fg-2">
                Arraste o gancho na prévia ao lado — está em {Math.round(lugar.x)}% /{' '}
                {Math.round(lugar.y)}% do quadro. Cada trecho ainda pode mover o seu.
              </p>
            </div>
          </Campo>

          <Campo titulo="Guardar o preset">
            <div className="flex flex-wrap items-center gap-1.5">
              <Input name="nome"
                value={nome}
                onChange={(e) => setNome(e.target.value)}
                aria-label="Nome do preset de gancho"
                placeholder="ex.: amarelo com caixa"
                className="h-8 max-w-[260px] text-pequeno"
              />
              <Button variant="secundario"
                size="pq"
                disabled={!nome.trim() || gravando}
                onClick={() =>
                  void salvar(nome, { cor, realce, fonte, tamanho, duracao, ...lugar }, virarPadrao)
                }
              >
                {gravando ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="save" />}
                {preset ? 'Salvar alterações' : 'Criar preset'}
              </Button>
              {preset && (
                <Button size="pq" variant="fantasma" disabled={apagando} onClick={apagar}>
                  <Icon name="trash-2" />
                  apagar
                </Button>
              )}
            </div>
            <label className="mt-2 flex items-center gap-1.5 text-micro text-fg-3">
              <input name="virar_padrao"
                type="checkbox"
                checked={virarPadrao}
                onChange={(e) => setVirarPadrao(e.target.checked)}
              />
              usar como gancho padrão deste corte
            </label>
            {erro && <p className="mt-1 text-micro text-aviso">{erro}</p>}
          </Campo>
        </div>

        <aside className="space-y-1.5 lg:sticky lg:top-0 lg:self-start">
          {plano ? (
            <PalcoPrevia plano={plano} video={video}>
              {sobreposicoes}
            </PalcoPrevia>
          ) : (
            <div
              className="relative mx-auto w-full max-w-[220px] aspect-[9/16] overflow-hidden rounded-ladrilho border border-fio-2 bg-black [container-type:inline-size]"
            >
              {sobreposicoes}
            </div>
          )}
          <p className="text-center text-micro leading-relaxed text-fg-2">
            {amostra?.gancho_tela
              ? 'Com o gancho do trecho em foco, como sai no arquivo.'
              : 'Com uma frase de amostra — o trecho em foco ainda não tem gancho.'}
          </p>
        </aside>
      </div>
    </Modal>
  );
}

function Campo({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-1.5 font-code text-micro text-fg-2">
        {titulo}
      </h3>
      {children}
    </section>
  );
}

function Passo({
  rotulo,
  menos,
  mais,
  noMinimo,
  noMaximo,
  nome,
}: {
  rotulo: string;
  menos: () => void;
  mais: () => void;
  noMinimo: boolean;
  noMaximo: boolean;
  nome: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <Button variant="secundario" size="pq" aria-label={`Diminuir ${nome}`} disabled={noMinimo} onClick={menos}>
        <Icon name="minus" />
      </Button>
      <span className="w-[46px] text-center font-code text-corpo tabular-nums text-fg">
        {rotulo}
      </span>
      <Button variant="secundario" size="pq" aria-label={`Aumentar ${nome}`} disabled={noMaximo} onClick={mais}>
        <Icon name="plus" />
      </Button>
    </div>
  );
}
