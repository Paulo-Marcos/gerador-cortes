/**
 * Campo mm:ss de uma borda de intervalo do painel de layout. O texto é livre
 * enquanto se edita; só ao sair do campo ele vira segundos.
 */
import { useEffect, useState } from 'react';
import { Input } from '@/components/ui/input';
import { segParaMmSs } from '../../timeUtils';

/** Aceita segundos, mm:ss ou hh:mm:ss; devolve `null` quando não é um tempo. */
function parseTimeInput(text: string): number | null {
  const t = text.trim();
  if (!t) return null;
  if (t.includes(':')) {
    const parts = t.split(':');
    if (parts.length > 3) return null;
    const nums = parts.map((part) => Number(part));
    if (nums.some((n) => !Number.isFinite(n))) return null;
    return nums.reduce((acc, n) => acc * 60 + n, 0);
  }
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
}

export function TimeField({
  id,
  campo,
  valueSeg,
  onCommit,
  ariaLabel,
}: {
  id?: string;
  campo: string;
  valueSeg: number;
  onCommit: (seg: number) => void;
  ariaLabel: string;
}) {
  const [text, setText] = useState(() => segParaMmSs(valueSeg, true));
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    if (!editing) setText(segParaMmSs(valueSeg, true));
  }, [valueSeg, editing]);

  const commit = () => {
    setEditing(false);
    const seg = parseTimeInput(text);
    if (seg === null) {
      setText(segParaMmSs(valueSeg, true));
      return;
    }
    onCommit(seg);
  };

  return (
    <Input
      id={id}
      name={campo}
      type="text"
      inputMode="numeric"
      aria-label={ariaLabel}
      value={text}
      placeholder="mm:ss"
      onFocus={() => setEditing(true)}
      onChange={(event) => setText(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === 'Enter') event.currentTarget.blur();
      }}
      aparencia="sala"
      // D-1230: a largura mínima vem do conteúdo — 8 dígitos mono ("999:59.9"), mais
      // o recuo (px-2) e a borda. Quem não couber ao lado quebra a linha.
      className="num h-7 min-w-[calc(8ch+18px)] px-2 text-pequeno"
    />
  );
}
