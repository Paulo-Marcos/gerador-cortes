import { useMemo } from 'react';
import { Busca } from '@/components/ui/busca';
import { Chip } from '@/components/ui/chip';
import { ConfirmDialog, useConfirmacao } from '@/components/ui/confirm-dialog';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { EstadoCarregando, EstadoVazio } from '@/components/ui/estado-vazio';
import { Select } from '@/components/ui/select';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { useDesfazerPassagem } from '@/features/editor/temas/usePassagensDoCorte';
import { segParaHms } from '@/features/editor/timeUtils';
import { mensagemErro } from '@/lib/mensagemErro';
import { umDe, useParametrosDaUrl } from '@/shared/url/useParametrosDaUrl';
import { useDefinirChrome } from '@/upgrade/UpgradeChrome';
import { CartaoDaPassagem } from './CartaoDaPassagem';
import { filtrarPassagens, ORDENS, ordenarPassagens, resumoDaPagina, temasDasPassagens } from './regrasDaPagina';
import { usePassagensGuardadas } from './usePassagensGuardadas';

const VALORES_DE_ORDEM = ORDENS.map((o) => o.valor);

/** RN-63: tudo o que o canal guardou, de todas as lives, por tema. */
export function TemasPage() {
  const { data, isPending, isError, error, refetch } = usePassagensGuardadas();
  const sub = data ? resumoDaPagina(data.passagens, data.espaco_dos_videos_mb) : undefined;
  useDefinirChrome({ sub }, [sub]);

  return (
    <div className="flex flex-col gap-4 text-fg">
      {isError && !data ? (
        <EstadoDeErro
          titulo="Não foi possível carregar os temas"
          motivo={mensagemErro(error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void refetch()}
        />
      ) : isPending ? (
        <EstadoCarregando frase="Buscando as passagens guardadas…" />
      ) : data.passagens.length === 0 ? (
        <EstadoVazio
          icone="bookmark"
          titulo="Nenhuma passagem guardada ainda"
          descricao="No editor de um corte, use “Guardar para um tema”. O que você guardar, de qualquer live, aparece aqui."
        />
      ) : (
        <PassagensGuardadas passagens={data.passagens} />
      )}
    </div>
  );
}

function PassagensGuardadas({ passagens }: { passagens: PassagemComOrigem[] }) {
  const [parametros, gravar] = useParametrosDaUrl();
  const temas = useMemo(() => temasDasPassagens(passagens), [passagens]);
  // Um tema que ficou vazio deixa de existir: o filtro volta a "Todos".
  const temaId = umDe(parametros.get('tema'), temas.map((t) => t.id), '');
  const ordem = umDe(parametros.get('ordem'), VALORES_DE_ORDEM, 'guardadas');
  const busca = parametros.get('busca') ?? '';
  const visiveis = useMemo(
    () => ordenarPassagens(filtrarPassagens(passagens, { temaId, busca }), ordem),
    [passagens, temaId, busca, ordem],
  );
  const desfazer = useDesfazerPassagem();
  const confirmacao = useConfirmacao();

  const tirar = (p: PassagemComOrigem) =>
    confirmacao.executarOuPedir(
      {
        titulo: `Tirar de “${p.tema}”?`,
        detalhe: `${segParaHms(p.inicio_seg)} → ${segParaHms(p.fim_seg)}`,
        descricao: 'A fala e a anotação guardadas são apagadas, e o vídeo que ficou da live limpa também. Para tê-las de volta, é preciso guardar de novo pelo editor do corte.',
        confirmLabel: 'Tirar do tema',
        tone: 'danger',
      },
      () => desfazer.mutate(p.id),
    );

  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-[300px]">
          <Busca
            name="busca"
            value={busca}
            aoMudar={(texto) => gravar({ busca: texto }, { digitando: true })}
            placeholder="Buscar na fala ou na anotação"
            aria-label="Buscar na fala ou na anotação"
          />
        </div>
        <Chip pressionado={!temaId} contagem={passagens.length} onClick={() => gravar({ tema: null })}>
          Todos
        </Chip>
        {temas.map((t) => (
          <Chip key={t.id} pressionado={t.id === temaId} contagem={t.quantas} onClick={() => gravar({ tema: t.id })}>
            {t.nome}
          </Chip>
        ))}
        <div className="ml-auto w-[220px]">
          <Select
            name="ordem"
            aria-label="Ordem das passagens"
            opcoes={ORDENS}
            value={ordem}
            onValueChange={(valor) => gravar({ ordem: valor === 'guardadas' ? null : valor })}
          />
        </div>
      </div>
      {visiveis.length === 0 ? (
        <EstadoVazio
          icone="search"
          titulo="Nenhuma passagem com esse texto"
          descricao="A busca olha a fala e a anotação, só no tema escolhido."
          acao="Limpar busca"
          aoAgir={() => gravar({ busca: null })}
        />
      ) : (
        <ul className="cc-lista-longa flex flex-col gap-3 [--altura-do-item:150px]">
          {visiveis.map((p) => (
            <CartaoDaPassagem
              key={p.id}
              passagem={p}
              tirando={desfazer.isPending && desfazer.variables === p.id}
              onTirar={() => tirar(p)}
            />
          ))}
        </ul>
      )}
      <ConfirmDialog pedido={confirmacao.pedido} onCancel={confirmacao.cancelar} onConfirm={confirmacao.confirmar} />
    </>
  );
}
