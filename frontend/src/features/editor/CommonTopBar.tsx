import { useEffect, useState } from 'react';
import { Modal } from '@/components/ui/modal';
import { Button } from '@/components/ui/button';
import { buildReadingPatch, type ReadingPatch } from '@/lib/readingMetadata';

// ─────────────────────────────────────────────────────────────
// ReadingModal — captura autor + parte que compoem o prefixo
// "Leitura - {autor} - PT.{parte} | " no titulo do YouTube. Restaurado
// em D-069 (perdido na migracao F-024 RealEditorHeader → CommonTopBar).
// D-1217: a barra que dava nome ao arquivo saiu (ninguem a desenhava desde a
// D-728). O nome ficou porque um teste travado importa este caminho.
// ─────────────────────────────────────────────────────────────

export function ReadingModal({
  open,
  author,
  part,
  disabled,
  onClose,
  onSave,
}: {
  open: boolean;
  author: string;
  part: number;
  disabled?: boolean;
  onClose: () => void;
  onSave: (patch: ReadingPatch) => void;
}) {
  const [draftAuthor, setDraftAuthor] = useState(author);
  const [draftPart, setDraftPart] = useState(String(part || 1));

  useEffect(() => {
    setDraftAuthor(author);
    setDraftPart(String(part || 1));
  }, [author, part]);
  // D-1208: o rascunho sobrevive ao fechar; quem sai sem o OK o joga fora, depois de confirmar.
  const fechar = () => {
    setDraftAuthor(author);
    setDraftPart(String(part || 1));
    onClose();
  };

  return (
    <Modal
      open={open} pendente={draftAuthor !== author || draftPart !== String(part || 1)}
      onClose={fechar}
      title="Leitura"
      description="Preencha os dados que entram no prefixo do titulo."
      size="sm"
      footer={
        <>
          <Button type="button" variant="fantasma" size="pq" onClick={fechar}>
            Cancelar
          </Button>
          <Button variant="secundario" type="submit" form="reading-form" size="pq" disabled={disabled}>
            OK
          </Button>
        </>
      }
    >
      <form
        id="reading-form"
        className="grid gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          onSave(buildReadingPatch(draftAuthor, draftPart));
        }}
      >
        <label className="grid gap-1.5 text-xs font-semibold text-fg-3">
          Autor
          <input name="autor_leitura" type="text"
            value={draftAuthor}
            onChange={(event) => setDraftAuthor(event.target.value)}
            disabled={disabled}
            placeholder="Autor"
            autoFocus
            className="h-9 rounded-etiqueta border border-fio-2 bg-painel-solido px-3 text-sm font-medium text-fg outline-none focus:border-info focus-visible:ring-2 focus-visible:ring-foco"
          />
        </label>
        <label className="grid gap-1.5 text-xs font-semibold text-fg-3">
          Parte
          <input name="parte_leitura" inputMode="numeric"
            type="number"
            min={1}
            value={draftPart}
            onChange={(event) => setDraftPart(event.target.value)}
            disabled={disabled}
            className="h-9 rounded-etiqueta border border-fio-2 bg-painel-solido px-3 text-sm font-medium text-fg outline-none focus:border-info focus-visible:ring-2 focus-visible:ring-foco"
          />
        </label>
      </form>
    </Modal>
  );
}
