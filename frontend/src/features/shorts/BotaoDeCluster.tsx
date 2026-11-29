import { Button } from '@/components/ui/button';

/**
 * D-581: um botão dentro de um cluster do cabeçalho.
 *
 * Existe para que os controles do MESMO assunto pareçam um controle só: seis
 * caixas iguais em fila são exatamente o que faz o olho parar de distinguir
 * grupos. Aqui a caixa é do cluster, e o botão é o `fantasma` da Sala, sem borda
 * nem fundo, que só se acende (D-1216).
 */
export function BotaoDeCluster({
  ativo,
  onClick,
  titulo,
  rotulo,
  desabilitado = false,
  soIcone = false,
  children,
}: {
  ativo: boolean;
  onClick: () => void;
  titulo: string;
  rotulo: string;
  desabilitado?: boolean;
  soIcone?: boolean;
  children: React.ReactNode;
}) {
  return (
    <Button
      type="button"
      variant="fantasma"
      size="pq"
      onClick={onClick}
      disabled={desabilitado}
      title={titulo}
      aria-label={rotulo}
      aria-pressed={ativo}
      soIcone={soIcone}
    >
      {children}
      {!soIcone && rotulo}
    </Button>
  );
}
