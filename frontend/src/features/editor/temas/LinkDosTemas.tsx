import { Link } from 'react-router-dom';
import { LinkDeAcao } from '@/components/ui/link-de-acao';

/** Do painel do corte para tudo o que o canal já guardou (RN-61). */
export function LinkDosTemas() {
  return (
    <LinkDeAcao asChild>
      <Link to="/temas">Ver todos os temas</Link>
    </LinkDeAcao>
  );
}
