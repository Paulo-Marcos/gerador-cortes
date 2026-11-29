import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { RouterProvider } from 'react-router-dom';
import { router } from './routes';
import { TooltipProvider } from './components/ui/tooltip';
import { iniciarTema } from './lib/tema';
import { ToastProvider } from './components/ui/toaster';
import './index.css';

// D-1133: o tema (Escuro, Claro ou Auto) entra no <html> antes do React, para a
// tela não piscar no tema errado.
iniciarTema();

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const rootEl = document.getElementById('root');
if (!rootEl) throw new Error('#root element not found');

createRoot(rootEl).render(
  <StrictMode>
    <ToastProvider>
      <TooltipProvider delayDuration={150}>
        <QueryClientProvider client={queryClient}>
          <RouterProvider router={router} />
        </QueryClientProvider>
      </TooltipProvider>
    </ToastProvider>
  </StrictMode>,
);
