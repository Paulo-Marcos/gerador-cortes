import { useMemo, useState } from 'react';
import { Busca } from '@/components/ui/busca';
import { Chip } from '@/components/ui/chip';
import { EstadoVazio } from '@/components/ui/estado-vazio';
import { Select } from '@/components/ui/select';
import {
  contarPorFiltro,
  filtrarProjetos,
  FILTERS,
  lerPreferenciaDaBiblioteca,
  PREFERENCIA_BIBLIOTECA_KEY,
  SORTS,
  type FilterKey,
  type PreferenciaDaBiblioteca,
  type SortKey,
} from '@/features/projetos/bibliotecaFiltros';
import { ProjetoCardAp } from '@/features/projetos/ProjetoCardAp';
import { umDe, useParametrosDaUrl } from '@/shared/url/useParametrosDaUrl';
import type { Projeto } from '@/types/models';

// D-1148 (E-069 H-15; DIRECAO §7.1) · A lista inteira, com os chips de filtro e a grade.
// D-1282: é a Biblioteca, sem a sala na frente. As regras de filtro e a memória do filtro
// e da ordem (D-610) são as de `bibliotecaFiltros`.

function lerPreferenciaSalva() {
  try {
    return lerPreferenciaDaBiblioteca(window.localStorage.getItem(PREFERENCIA_BIBLIOTECA_KEY));
  } catch {
    return lerPreferenciaDaBiblioteca(null);
  }
}

/** Grava só o que a pessoa mudou: o que veio num link não vira preferência. */
function salvarEscolha(escolha: Partial<PreferenciaDaBiblioteca>) {
  try {
    const proxima = { ...lerPreferenciaSalva(), ...escolha };
    window.localStorage.setItem(PREFERENCIA_BIBLIOTECA_KEY, JSON.stringify(proxima));
  } catch {
    // sem localStorage a Biblioteca só não lembra — nada quebra
  }
}

const CHAVES_DE_FILTRO = FILTERS.map((f) => f.key);
const CHAVES_DE_ORDEM = SORTS.map((s) => s.key);

/**
 * D-1237 (DIRECAO §8.2): filtro, ordem e busca na URL. Com o parâmetro, a URL manda; sem
 * ele, vale a preferência salva. Escolher na tela grava nas duas, e o padrão também vai
 * escrito na URL: omitido, a preferência passaria por cima dele.
 */
function useRecorteDaLista() {
  // A preferência de quando a lista abriu: é o que o passo sem parâmetro mostrava, e é a
  // ele que o voltar devolve.
  const [aoAbrir] = useState(lerPreferenciaSalva);
  const [parametros, gravar] = useParametrosDaUrl();
  const filtro = umDe(parametros.get('filtro'), CHAVES_DE_FILTRO, aoAbrir.filtro);
  const ordem = umDe(parametros.get('ordem'), CHAVES_DE_ORDEM, aoAbrir.ordem);
  return {
    filtro,
    ordem,
    busca: parametros.get('busca') ?? '',
    setFiltro: (novo: FilterKey) => {
      if (novo !== filtro) gravar({ filtro: novo });
      salvarEscolha({ filtro: novo });
    },
    setOrdem: (nova: SortKey) => {
      if (nova !== ordem) gravar({ ordem: nova });
      salvarEscolha({ ordem: nova });
    },
    // O termo não é lembrado (D-610): esquecido, esconderia lives sem a tela explicar.
    setBusca: (texto: string) => gravar({ busca: texto }, { digitando: true }),
  };
}

const OPCOES_DE_ORDEM = SORTS.map((s) => ({ valor: s.key, rotulo: s.label }));

export function ListaCompleta({ projetos }: { projetos: Projeto[] }) {
  const { filtro, ordem, busca, setFiltro, setOrdem, setBusca } = useRecorteDaLista();

  const visiveis = useMemo(() => filtrarProjetos(projetos, { filtro, busca, ordem }), [projetos, filtro, busca, ordem]);
  const contagens = useMemo(() => contarPorFiltro(projetos), [projetos]);

  return (
    <section aria-label="Todas as lives" className="flex flex-col gap-4">
      <h2 className="text-secao text-fg">Todas as lives</h2>
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-full max-w-[280px]">
          <Busca name="busca" value={busca} aoMudar={setBusca} placeholder="Buscar pelo título da live" aria-label="Buscar pelo título da live" />
        </div>
        {FILTERS.map((f) => (
          <Chip key={f.key} pressionado={f.key === filtro} contagem={contagens[f.key]} onClick={() => setFiltro(f.key)}>
            {f.label}
          </Chip>
        ))}
        <div className="ml-auto w-[190px]">
          <Select name="ordem"
            aria-label="Ordenar as lives"
            opcoes={OPCOES_DE_ORDEM}
            value={ordem}
            onValueChange={(v) => setOrdem(v as SortKey)}
          />
        </div>
      </div>
      {visiveis.length === 0 ? (
        <EstadoVazio
          icone="search"
          titulo="Nenhuma live neste filtro"
          descricao="Troque o filtro ou apague a busca para ver as outras."
        />
      ) : (
        // D-1203: o cartão em pé mede de 331 a 374 px conforme a largura da coluna (343 em
        // 1920); o miolo é isso menos 24 px de padding e 2 de borda.
        <div className="cc-lista-longa grid gap-3 [--altura-do-item:320px] [grid-template-columns:repeat(auto-fill,minmax(280px,1fr))]">
          {visiveis.map((p) => (
            <ProjetoCardAp key={p.id} projeto={p} />
          ))}
        </div>
      )}
    </section>
  );
}
