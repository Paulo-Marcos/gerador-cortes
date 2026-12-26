import { PalcoDoCortePelaRota } from '@/features/channels/palcoDoEscopo';
import { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';
import App from '@/App';
import { SoFireQueExiste, SoLiveQueExiste } from '@/upgrade/SoOQueExiste';
import { ErroDaPagina, ErroDoApp } from '@/upgrade/TelaDeErro';
import { UmaTelaPorCorte } from '@/upgrade/UmaTelaPorCorte';

const EditorPage = lazy(() =>
  import('@/features/editor/EditorPage').then((m) => ({ default: m.EditorPage })),
);
const FinalReviewPage = lazy(() =>
  import('@/features/final-review/FinalReviewPage').then((m) => ({ default: m.FinalReviewPage })),
);
const LiveSearchPage = lazy(() =>
  import('@/features/lives/LiveSearchPage').then((m) => ({ default: m.LiveSearchPage })),
);
const RankingLivesPage = lazy(() =>
  import('@/features/lives/RankingLivesPage').then((m) => ({ default: m.RankingLivesPage })),
);
const MetadataPage = lazy(() =>
  import('@/features/metadata/MetadataPage').then((m) => ({ default: m.MetadataPage })),
);
const ScenesPostProductionPage = lazy(() =>
  import('@/features/post-production/ScenesPostProductionPage').then((m) => ({
    default: m.ScenesPostProductionPage,
  })),
);
const ThumbnailPadroesPage = lazy(() =>
  import('@/features/thumbnail-padroes/ThumbnailPadroesPage').then((m) => ({
    default: m.ThumbnailPadroesPage,
  })),
);
const ChannelsPage = lazy(() =>
  import('@/features/channels/ChannelsPage').then((m) => ({ default: m.ChannelsPage })),
);
// E-022: Área de Análises (telemetria proposta×final + desempenho YouTube).
const AnalisesPage = lazy(() =>
  import('@/features/analises/AnalisesPage').then((m) => ({ default: m.AnalisesPage })),
);
// Workbench Etapa 7: página de Atalhos renderizada do shortcutsRegistry.
const ShortsPage = lazy(() =>
  import('./features/shorts/ShortsPage').then((m) => ({ default: m.default })),
);
const FireDetalhePage = lazy(() =>
  import('./features/shorts/FireDetalhePage').then((m) => ({ default: m.default })),
);
// D-581: a segunda tela de cada Fire — a prateleira dos aprovados, com o
// despacho em massa. Rota irma da edicao, e nao aba dentro dela: sao dois
// trabalhos com posturas opostas, e a URL propria e o que deixa cada um
// linkavel e recarregavel no lugar onde o operador estava.
const WorkspaceDoFirePage = lazy(() =>
  import('./features/shorts/WorkspaceDoFirePage').then((m) => ({ default: m.default })),
);
// D-611: a central de prontos — todo short que falta em alguma rede, de
// qualquer corte. Rota propria e fora de /shorts/:corteId: ela nao pertence a
// corte nenhum, e e isso que ela resolve.
const ShortsProntosPage = lazy(() =>
  import('./features/shorts/ShortsProntosPage').then((m) => ({ default: m.default })),
);
// RN-63: o que foi guardado para vídeos temáticos, de todas as lives.
const TemasPage = lazy(() =>
  import('@/features/temas/TemasPage').then((m) => ({ default: m.TemasPage })),
);
// RN-66: escolher e ordenar as passagens de um tema para um vídeo.
const MontagemPage = lazy(() =>
  import('@/features/temas/montagem/MontagemPage').then((m) => ({ default: m.MontagemPage })),
);
const AtalhosPage = lazy(() =>
  import('@/features/atalhos/AtalhosPage').then((m) => ({ default: m.AtalhosPage })),
);
// D-599 Etapa 0: vitrine da fundacao visual do upgrade de layout. Rota de
// nivel superior (fora do <App/>) de proposito — ver UpgradeKitPage.
const UpgradeKitPage = lazy(() => import('@/upgrade/UpgradeKitPage'));
// D-599 Etapa 1: a casca com os dados de demonstracao da LIVE 267.
// D-599 Etapa 2: a Biblioteca na linguagem nova. A troca e feita aqui, uma
// vez, na montagem do router — a mesma leitura de flag que o AppShell faz
// para escolher a casca. Assim tela e casca nunca ficam em versoes
// diferentes dentro da mesma sessao.
const BibliotecaPage = lazy(() => import('@/features/projetos/BibliotecaPage'));
const WorkspaceProjetoPage = lazy(() => import('@/features/projeto-detalhe/WorkspaceProjetoPage'));
// D-599: telas que o design pede e o app ainda nao tinha.
const FilaPage = lazy(() => import('@/features/fila/FilaComPendencias'));
const Erro404Page = lazy(() => import('@/upgrade/Erro404Page'));

export const router = createBrowserRouter([
  {
    path: '/',
    element: <App />,
    errorElement: <ErroDoApp />,
    // Rota sem caminho, em volta de todas as páginas: o erro de uma delas fica no miolo, com o menu.
    children: [{ errorElement: <ErroDaPagina />, children: [
      { index: true, element: <Navigate to="/projetos" replace /> },
      { path: 'projetos', element: <BibliotecaPage /> },
      // Rota sem caminho: só pergunta se a live existe antes de abrir a tela dela.
      {
        element: <SoLiveQueExiste />,
        children: [
          {
            path: 'projetos/:id',
            element: <WorkspaceProjetoPage />,
          },
          { path: 'projetos/:id/cortes', element: <EditorPage /> },
          { path: 'projetos/:id/cortes/:corteId', element: <UmaTelaPorCorte><EditorPage /></UmaTelaPorCorte> },
          { path: 'projetos/:id/metadados', element: <MetadataPage /> },
          { path: 'projetos/:id/post-production', element: <UmaTelaPorCorte><PalcoDoCortePelaRota tipo="horizontal"><ScenesPostProductionPage /></PalcoDoCortePelaRota></UmaTelaPorCorte> },
          { path: 'projetos/:id/final-review', element: <UmaTelaPorCorte><FinalReviewPage /></UmaTelaPorCorte> },
          // /export foi aposentada (A6d): redireciona para a tela viva de pos-producao,
          // preservando favoritos antigos em vez de devolver 404. O relative="path" e
          // obrigatorio: sem ele o `..` sobe um nivel de ROTA (as rotas aqui sao filhas
          // planas de `/`) e o destino vira /post-production, sem o id do projeto.
          {
            path: 'projetos/:id/export',
            element: <Navigate to="../post-production" replace relative="path" />,
          },
        ],
      },
      { path: 'buscar-lives', element: <LiveSearchPage /> },
      { path: 'ranking-lives', element: <RankingLivesPage /> },
      { path: 'padroes-thumbnail', element: <ThumbnailPadroesPage /> },
      { path: 'canais', element: <ChannelsPage /> },
      { path: 'analises', element: <AnalisesPage /> },
      { path: 'shorts', element: <ShortsPage /> },
      { path: 'prontos', element: <ShortsProntosPage /> },
      {
        element: <SoFireQueExiste />,
        children: [
          { path: 'shorts/:corteId', element: <PalcoDoCortePelaRota tipo="short"><FireDetalhePage /></PalcoDoCortePelaRota> },
          { path: 'shorts/:corteId/workspace', element: <PalcoDoCortePelaRota tipo="short"><WorkspaceDoFirePage /></PalcoDoCortePelaRota> },
        ],
      },
      { path: 'temas', element: <TemasPage /> },
      { path: 'temas/:temaId/montagem', element: <MontagemPage /> },
      { path: 'atalhos', element: <AtalhosPage /> },
      // D-1178: Novidades é a segunda aba de Atalhos (DIRECAO §7.13); /novidades abre nela.
      { path: 'novidades', element: <AtalhosPage /> },
      { path: 'fila', element: <FilaPage /> },
      {
        path: '*',
        element: <Erro404Page />,
      },
    ] }],
  },
  // Andaime de dev: fora da casca e fora do build. `import.meta.env.DEV` é
  // estático — em produção o Vite remove as rotas e os dois chunks junto.
  ...(import.meta.env.DEV
    ? [
        {
          path: '/upgrade/kit',
          errorElement: <ErroDoApp />,
          element: (
            <Suspense fallback={null}>
              <UpgradeKitPage />
            </Suspense>
          ),
        },
      ]
    : []),
]);
