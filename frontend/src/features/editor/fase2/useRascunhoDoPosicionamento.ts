// D-1250: o rascunho da caixa de posicionamento — recortes, fundo, placa, o que está
// selecionado e as caixas do nome do preset. Recomeça quando a caixa ABRE, e só aí: as
// props chegam como objetos novos a cada desenho do pai (o padrão do canal os monta de
// novo), e reagir a elas zerava a edição em curso e fechava o diálogo do nome.
import { useEffect, useEffectEvent, useState } from 'react';
import type {
  YoutubeBackgroundId,
  YoutubePlaca,
  YoutubeSharedConfig,
} from '@/shared/palco/youtubeLayout';
import type { GrupoDoModal } from './MenuDoModal';
import type { SharedRectKey } from './posicionamentoControls';

interface AoAbrir {
  open: boolean;
  initialConfig: YoutubeSharedConfig;
  fundo: YoutubeBackgroundId;
  placa: YoutubePlaca;
  isFullMode: boolean;
}

const rectInicial = (isFullMode: boolean): SharedRectKey =>
  isFullMode ? 'crop_tela' : 'crop_facecam';

export function useRascunhoDoPosicionamento({
  open,
  initialConfig,
  fundo,
  placa,
  isFullMode,
}: AoAbrir) {
  const [config, setConfig] = useState<YoutubeSharedConfig>(initialConfig);
  const [draftFundo, setDraftFundo] = useState<YoutubeBackgroundId>(fundo);
  const [draftPlaca, setDraftPlaca] = useState<YoutubePlaca>(placa);
  const [rectKey, setRectKey] = useState<SharedRectKey>(rectInicial(isFullMode));
  // D-927: o grupo de ajustes aberto no menu da esquerda.
  const [grupo, setGrupo] = useState<GrupoDoModal>('telas');
  const [drawingEnabled, setDrawingEnabled] = useState(false);
  const [presetSelecionado, setPresetSelecionado] = useState<string>('');
  const [salvarPresetOpen, setSalvarPresetOpen] = useState(false);
  const [nomePreset, setNomePreset] = useState('');
  const [renomearPresetOpen, setRenomearPresetOpen] = useState(false);
  const [nomeRenomear, setNomeRenomear] = useState('');

  const recomecar = useEffectEvent(() => {
    setConfig(initialConfig);
    setDraftFundo(fundo);
    setDraftPlaca(placa);
    setRectKey(rectInicial(isFullMode));
    setGrupo('telas');
    setDrawingEnabled(false);
    setPresetSelecionado('');
    setSalvarPresetOpen(false);
    setNomePreset('');
    setRenomearPresetOpen(false);
    setNomeRenomear('');
  });
  useEffect(() => {
    if (open) recomecar();
  }, [open]);

  return {
    config,
    setConfig,
    draftFundo,
    setDraftFundo,
    draftPlaca,
    setDraftPlaca,
    rectKey,
    setRectKey,
    grupo,
    setGrupo,
    drawingEnabled,
    setDrawingEnabled,
    presetSelecionado,
    setPresetSelecionado,
    salvarPresetOpen,
    setSalvarPresetOpen,
    nomePreset,
    setNomePreset,
    renomearPresetOpen,
    setRenomearPresetOpen,
    nomeRenomear,
    setNomeRenomear,
  };
}
