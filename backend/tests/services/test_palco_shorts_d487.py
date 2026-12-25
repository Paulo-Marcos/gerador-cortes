"""D-487: de onde vêm as regiões do palco de um corte.

A armadilha que motivou esta demanda vir ANTES da composição: sem região
marcada, o palco cai em "pessoa cheia" usando o quadro INTEIRO — e o chrome
verde da live volta, que é justamente o que o palco existe para evitar. O corte
real do dev está assim (`{"modo_padrao": "full", "regioes": []}`).

Por isso `origem` volta em toda resposta: um palco montado errado precisa dizer
POR QUE está assim, senão o operador mexe no arranjo achando que o problema é o
modelo, quando é a falta de região.
"""

import json

import pytest
import pytest_asyncio
from app.models import Base, Corte, LayoutPreset, Projeto, Short
from app.services import palco_shorts as servico
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

FACECAM = {"x": 24, "y": 410, "w": 340, "h": 260}
TELA = {"x": 365, "y": 180, "w": 1325, "h": 720}

PRESET_COMPARTILHADO = {
    "compartilhada": {"telas": 2, "crop_facecam": FACECAM, "crop_tela": TELA},
    "fundo": "hud-topo",
}
PRESET_VAZIO = {"fundo": "hud-topo", "placa": {"nome": "", "papel": ""}}


@pytest_asyncio.fixture
async def ambiente(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", factory)

    async with factory() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                inicio_seg=0.0,
                fim_seg=100.0,
                inicio_hms="00:00:00.000",
                fim_hms="00:01:40.000",
                # O caso real: corte nunca posicionado.
                layout_youtube=json.dumps({"modo_padrao": "full", "regioes": []}),
            )
        )
        db.add(Short(id="s1", corte_id="c1", numero=1, inicio_seg=10.0, fim_seg=40.0))
        db.add(
            LayoutPreset(
                id="pre-1",
                nome="Comp. 2 OBS",
                tipo="posicionamento",
                payload=json.dumps(PRESET_COMPARTILHADO),
            )
        )
        db.add(
            LayoutPreset(
                id="pre-vazio",
                nome="Sem regiao",
                tipo="posicionamento",
                payload=json.dumps(PRESET_VAZIO),
            )
        )
        await db.commit()

    yield factory
    await engine.dispose()


class TestCatalogo:
    def test_traz_os_arranjos_com_o_porque(self):
        """D-507: os dois "cheia" eram um so. A janela da pessoa entrou depois (#625)."""
        catalogo = servico.catalogo_arranjos()

        assert [a["chave"] for a in catalogo] == [
            "cheia",
            "pessoa_em_janela",
            "dividida_empilhada",
            "dividida_insert",
        ]
        for arranjo in catalogo:
            assert arranjo["porque"], "escolher sem saber para que serve e adivinhacao"

    def test_o_catalogo_diz_o_que_as_regioes_do_corte_permitem(self):
        """Oferecer tela dividida a um corte so com a pessoa e mentir devagar."""
        catalogo = servico.catalogo_arranjos({"pessoa": FACECAM})

        possiveis = {a["chave"]: a["possivel"] for a in catalogo}
        assert possiveis == {
            "cheia": True,
            "pessoa_em_janela": True,
            "dividida_empilhada": False,
            "dividida_insert": False,
        }


class TestDescrever:
    @pytest.mark.asyncio
    async def test_corte_sem_posicionamento_admite_que_nao_tem_regiao(self, ambiente):
        """O caso real. Sem isto o operador nao entende por que o verde ficou."""
        estado = await servico.descrever("c1")

        assert estado["origem"] == servico.ORIGEM_NENHUMA
        assert estado["regioes"] == {}

    @pytest.mark.asyncio
    async def test_oferece_os_presets_que_tem_regiao(self, ambiente):
        estado = await servico.descrever("c1")
        nomes = [p["nome"] for p in estado["presets_disponiveis"]]

        assert "Comp. 2 OBS" in nomes
        assert "Sem regiao" not in nomes, "preset sem crop nao serve de nada aqui"

    @pytest.mark.asyncio
    async def test_layout_do_corte_serve_sem_cadastro_nenhum(self, ambiente):
        """Corte ja posicionado para o horizontal ja tem os crops."""
        async with ambiente() as db:
            corte = await db.get(Corte, "c1")
            corte.layout_youtube = json.dumps({"crop_facecam": FACECAM, "crop_tela": TELA})
            await db.commit()

        estado = await servico.descrever("c1")

        assert estado["origem"] == servico.ORIGEM_LAYOUT
        assert estado["regioes"] == {"pessoa": FACECAM, "tela": TELA}
        assert estado["arranjo_sugerido"] == "dividida_empilhada"

    @pytest.mark.asyncio
    async def test_corte_inexistente_e_404(self, ambiente):
        with pytest.raises(LookupError):
            await servico.descrever("nao-existe")


class TestEscolherPreset:
    @pytest.mark.asyncio
    async def test_o_preset_escolhido_passa_a_mandar(self, ambiente):
        estado = await servico.escolher_preset("c1", "pre-1")

        assert estado["origem"] == servico.ORIGEM_PRESET
        assert estado["preset"] == "Comp. 2 OBS"
        assert estado["regioes"] == {"pessoa": FACECAM, "tela": TELA}

    @pytest.mark.asyncio
    async def test_preset_vence_o_layout_do_corte(self, ambiente):
        """A escolha explicita do operador ganha da deducao."""
        outro = {"x": 0, "y": 0, "w": 100, "h": 100}
        async with ambiente() as db:
            corte = await db.get(Corte, "c1")
            corte.layout_youtube = json.dumps({"crop_facecam": outro})
            await db.commit()

        estado = await servico.escolher_preset("c1", "pre-1")

        assert estado["regioes"]["pessoa"] == FACECAM

    @pytest.mark.asyncio
    async def test_preset_sem_regiao_e_recusado(self, ambiente):
        """Apontar para um preset vazio deixaria o corte PARECENDO configurado."""
        with pytest.raises(ValueError, match="quadro inteiro"):
            await servico.escolher_preset("c1", "pre-vazio")

    @pytest.mark.asyncio
    async def test_vazio_volta_ao_automatico(self, ambiente):
        await servico.escolher_preset("c1", "pre-1")

        estado = await servico.escolher_preset("c1", "")

        assert estado["origem"] == servico.ORIGEM_NENHUMA

    @pytest.mark.asyncio
    async def test_preset_inexistente_e_404(self, ambiente):
        with pytest.raises(LookupError):
            await servico.escolher_preset("c1", "nao-existe")


class TestResolverParaRender:
    @pytest.mark.asyncio
    async def test_sem_regiao_devolve_plano_nulo_e_diz_o_porque(self, ambiente):
        """Degradar para o recorte antigo e melhor que abortar — mas tem de constar."""
        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["plano"] is None
        assert resolvido["origem"] == servico.ORIGEM_NENHUMA

    @pytest.mark.asyncio
    async def test_com_preset_monta_o_plano_sugerido(self, ambiente):
        await servico.escolher_preset("c1", "pre-1")

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["arranjo"] == "dividida_empilhada"
        assert {r.regiao for r in resolvido["plano"].recortes} == {"pessoa", "tela"}

    @pytest.mark.asyncio
    async def test_a_escolha_do_operador_vence_o_sugerido(self, ambiente):
        await servico.escolher_preset("c1", "pre-1")
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.arranjo_palco = "dividida_insert"
            await db.commit()

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["arranjo"] == "dividida_insert"

    @pytest.mark.asyncio
    async def test_arranjo_que_as_regioes_nao_comportam_cai_no_sugerido(self, ambiente, caplog):
        """Preset so com facecam + operador pedindo tela: render segue, com aviso.

        Abortar o render por causa de uma escolha de arranjo seria punir o
        operador por experimentar; seguir calado esconderia que ele nao recebeu
        o que pediu.
        """
        async with ambiente() as db:
            preset = await db.get(LayoutPreset, "pre-1")
            preset.payload = json.dumps({"crop_facecam": FACECAM})
            short = await db.get(Short, "s1")
            short.arranjo_palco = "dividida_empilhada"
            await db.commit()
        await servico.escolher_preset("c1", "pre-1")

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["arranjo"] == "cheia"
        assert "nao monta" in caplog.text
        assert "pessoa" in caplog.text, "o aviso precisa dizer com o QUE nao monta"

    @pytest.mark.asyncio
    async def test_short_inexistente_e_404(self, ambiente):
        with pytest.raises(LookupError):
            await servico.resolver_para_render("nao-existe")


class TestSimular:
    """D-500: o plano que ESTES ajustes dariam, sem tocar no banco.

    É o que permite a prévia redesenhar durante o arraste. A alternativa era
    portar a matemática de recorte para o frontend — a segunda implementação de
    geometria que este épico inteiro evitou, e que já custou dois bugs de
    divergência silenciosa (D-490, D-493).
    """

    @pytest_asyncio.fixture
    async def com_regiao(self, ambiente):
        await servico.escolher_preset("c1", "pre-1")
        return ambiente

    @pytest.mark.asyncio
    async def test_o_ajuste_hipotetico_muda_o_desenho(self, com_regiao):
        gravado = await servico.plano_desenhavel("s1")
        alvo = {"x": 40, "y": 900, "w": 500, "h": 500}

        simulado = await servico.plano_desenhavel("s1", {"pessoa": alvo})

        assert simulado["slots"]["pessoa"] == alvo
        assert simulado["slots"]["pessoa"] != gravado["slots"]["pessoa"]

    @pytest.mark.asyncio
    async def test_simular_nao_grava(self, com_regiao):
        """Se gravasse, cada quadro do arraste viraria um estado do banco."""
        await servico.plano_desenhavel("s1", {"pessoa": {"x": 40, "y": 900, "w": 500, "h": 500}})

        async with com_regiao() as db:
            short = await db.get(Short, "s1")
            assert short.ajustes_palco in ("", "{}")

        assert (await servico.plano_desenhavel("s1"))["ajustados"] == []

    @pytest.mark.asyncio
    async def test_o_video_dentro_do_bloco_reflui_junto(self, com_regiao):
        """O ponto da demanda.

        Antes, arrastar movia um retângulo vazio: o `destino` do recorte só
        mudava depois do refetch. Se a simulação devolvesse o slot novo com o
        desenho velho, o arraste continuaria mentindo — só que mais rápido.
        """
        gravado = await servico.plano_desenhavel("s1")

        simulado = await servico.plano_desenhavel(
            "s1", {"pessoa": {"x": 40, "y": 900, "w": 500, "h": 500}}
        )

        # A ordem dos recortes e a de empilhamento do modelo, e nao muda.
        indice = list(gravado["slots"]).index("pessoa")
        antes, depois = gravado["recortes"][indice], simulado["recortes"][indice]

        assert depois["destino"] != antes["destino"]
        assert depois["recorta"] != antes["recorta"]

    @pytest.mark.asyncio
    async def test_ajuste_vazio_e_o_plano_gravado(self, com_regiao):
        """`{}` significa "sem override", não "apague os ajustes"."""
        async with com_regiao() as db:
            short = await db.get(Short, "s1")
            short.ajustes_palco = json.dumps({"pessoa": {"x": 10, "y": 20, "w": 300, "h": 300}})
            await db.commit()

        simulado = await servico.plano_desenhavel("s1", {})

        assert simulado["slots"]["pessoa"] == {"x": 10, "y": 20, "w": 300, "h": 300}

    @pytest.mark.asyncio
    async def test_arrastar_um_bloco_nao_devolve_o_outro_ao_lugar(self, com_regiao):
        """O arraste manda só o bloco na mão; o resto continua como está.

        Substituir o mapa inteiro faria a tela pular de volta ao padrão sempre
        que o operador mexesse na pessoa — e o pulo não teria explicação nenhuma
        na tela.
        """
        fixo = {"x": 0, "y": 0, "w": 1080, "h": 600}
        async with com_regiao() as db:
            short = await db.get(Short, "s1")
            short.ajustes_palco = json.dumps({"tela": fixo})
            await db.commit()

        simulado = await servico.plano_desenhavel(
            "s1", {"pessoa": {"x": 40, "y": 900, "w": 500, "h": 500}}
        )

        assert simulado["slots"]["tela"] == fixo

    @pytest.mark.asyncio
    async def test_simular_nao_esconde_a_moldura(self, com_regiao):
        """A assinatura do canal não é ajuste de bloco; ela fica.

        Sem isso o operador arrastaria vendo um enquadramento sem moldura e
        renderizaria outro com — a prévia deixaria de descrever o arquivo
        exatamente no momento em que ele está decidindo o enquadramento.
        """
        simulado = await servico.plano_desenhavel(
            "s1", {"pessoa": {"x": 40, "y": 900, "w": 500, "h": 500}}
        )

        assert simulado["faixas"], "a moldura sumiu no rascunho"

    @pytest.mark.asyncio
    async def test_short_inexistente_e_404(self, ambiente):
        with pytest.raises(LookupError):
            await servico.plano_desenhavel("nao-existe", {})


class TestRecorteDoShort:
    """D-499: o short marca o proprio recorte sobre o quadro-fonte.

    Ate aqui o CROP vinha pronto do preset e so o SLOT era editavel: dava para
    dizer onde o bloco cai, nao o que ele mostra. Numa live em que a facecam
    muda de lugar no meio, o preset do corte fica errado para UM trecho — e nao
    havia como consertar so aquele sem estragar os vizinhos.
    """

    OUTRO = {"x": 100, "y": 100, "w": 400, "h": 300}

    @pytest_asyncio.fixture
    async def com_preset(self, ambiente):
        await servico.escolher_preset("c1", "pre-1")
        return ambiente

    async def _gravar(self, ambiente, recortes):
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.recortes_palco = json.dumps(recortes)
            await db.commit()

    @pytest.mark.asyncio
    async def test_o_recorte_do_short_vence_o_do_preset(self, com_preset):
        await self._gravar(com_preset, {"pessoa": self.OUTRO})

        resolvido = await servico.resolver_para_render("s1")
        pessoa = next(r for r in resolvido["plano"].recortes if r.regiao == "pessoa")

        assert (pessoa.crop["x"], pessoa.crop["w"]) == (self.OUTRO["x"], self.OUTRO["w"])

    @pytest.mark.asyncio
    async def test_o_que_o_short_nao_marcou_continua_vindo_do_preset(self, com_preset):
        """Heranca PARCIAL, como no resto do projeto.

        Materializar as regioes do preset ao gravar apagaria a heranca: trocar
        de preset depois nao mudaria mais nada, e nada na tela diria por que.
        """
        await self._gravar(com_preset, {"pessoa": self.OUTRO})

        resolvido = await servico.resolver_para_render("s1")
        tela = next(r for r in resolvido["plano"].recortes if r.regiao == "tela")

        assert (tela.crop["x"], tela.crop["w"]) == (TELA["x"], TELA["w"])

    @pytest.mark.asyncio
    async def test_a_origem_passa_a_dizer_que_a_mao_entrou(self, com_preset):
        """ "preset" seria mentira depois de o operador arrastar o retangulo."""
        await self._gravar(com_preset, {"pessoa": self.OUTRO})

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["origem"] == servico.ORIGEM_RECORTE_DO_SHORT

    @pytest.mark.asyncio
    async def test_recorte_sem_area_e_ignorado(self, com_preset):
        """`crop=0:...` mata o ffmpeg com -22 no meio do render, longe daqui."""
        await self._gravar(com_preset, {"pessoa": {"x": 0, "y": 0, "w": 0, "h": 300}})

        resolvido = await servico.resolver_para_render("s1")
        pessoa = next(r for r in resolvido["plano"].recortes if r.regiao == "pessoa")

        assert pessoa.crop["w"] == FACECAM["w"]
        assert resolvido["origem"] == servico.ORIGEM_PRESET

    @pytest.mark.asyncio
    async def test_recorte_proprio_dispensa_preset(self, ambiente):
        """Um corte nunca posicionado ganha palco so com o retangulo da mao."""
        await self._gravar(ambiente, {"pessoa": self.OUTRO})

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["plano"] is not None
        assert resolvido["origem"] == servico.ORIGEM_RECORTE_DO_SHORT


class TestFundoDoPalco:
    """D-499: a cor de fundo sai da paleta do canal, nao de uma constante."""

    @pytest.mark.asyncio
    async def test_o_default_e_o_fundo_do_tema(self, ambiente):
        from app.infrastructure.channel_assets_sync import paleta_do_tema

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["fundo"] == paleta_do_tema().get("fundoPalco", "#0f1410")

    @pytest.mark.asyncio
    async def test_a_escolha_do_operador_manda(self, ambiente, monkeypatch):
        monkeypatch.setattr(
            servico, "paleta_do_tema", lambda: {"fundoPalco": "#0f1410", "outra": "#123456"}
        )
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.fundo_palco = "outra"
            await db.commit()

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["fundo"] == "#123456"

    @pytest.mark.asyncio
    async def test_cor_que_saiu_da_paleta_cai_no_default(self, ambiente, monkeypatch):
        """Guardamos a CHAVE, e o tema pode mudar. Isso nao pode virar erro."""
        monkeypatch.setattr(servico, "paleta_do_tema", lambda: {"fundoPalco": "#0f1410"})
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.fundo_palco = "cor-que-sumiu"
            await db.commit()

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["fundo"] == "#0f1410"

    @pytest.mark.asyncio
    async def test_a_previa_desenha_o_mesmo_fundo_do_render(self, ambiente, monkeypatch):
        """Duas leituras da mesma cor divergiriam sem ninguem notar."""
        monkeypatch.setattr(
            servico, "paleta_do_tema", lambda: {"fundoPalco": "#0f1410", "outra": "#123456"}
        )
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.fundo_palco = "outra"
            await db.commit()

        desenho = await servico.plano_desenhavel("s1")
        render = await servico.resolver_para_render("s1")

        assert desenho["fundo"] == render["fundo"]

    def test_o_catalogo_so_oferece_cores_opacas(self, monkeypatch):
        """rgba() de fundo revelaria o preto do encoder — a cor certa, lavada."""
        monkeypatch.setattr(
            servico,
            "paleta_do_tema",
            lambda: {"fundoPalco": "#0f1410", "verdeCard1": "rgba(44, 68, 56, 0.96)"},
        )

        chaves = [f["chave"] for f in servico.catalogo_fundos()]

        assert chaves == ["fundoPalco"]

    def test_o_default_vem_primeiro_no_seletor(self, monkeypatch):
        monkeypatch.setattr(
            servico,
            "paleta_do_tema",
            lambda: {"outra": "#123456", "fundoPalco": "#0f1410"},
        )

        catalogo = servico.catalogo_fundos()

        assert catalogo[0]["chave"] == "fundoPalco"
        assert catalogo[0]["padrao"] is True


class TestTexturaInvalida:
    """D-554: a chave que nao e textura cai no padrao, e nao na tela em branco.

    A gravacao de `fundo_editorial` aceita qualquer string de proposito — o
    catalogo de texturas muda com o tema, e um short antigo apontando para uma
    que saiu deve degradar, nao virar erro de escrita. O preco disso e que a
    validacao TEM de acontecer na leitura, e nao acontecia.

    Quem cobrou a conta foi um preset de palco salvo antes da D-552: naquela
    versao o campo `fundo` guardava uma CHAVE DE PALETA. Aplicar o preset
    copiava "verdeProfundo" para o campo que virou textura, o payload a
    entregava intacta, e a previa procurava um componente de fundo com esse
    nome. Nao existia — e a tela inteira dos shorts caiu com "Element type is
    invalid".
    """

    @pytest.mark.asyncio
    async def test_chave_de_paleta_no_lugar_da_textura_cai_no_padrao(self, ambiente):
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.fundo_editorial = "verdeProfundo"
            await db.commit()

        desenho = await servico.plano_desenhavel("s1")

        assert desenho["fundo_editorial"] == servico.FUNDO_EDITORIAL

    @pytest.mark.asyncio
    async def test_a_textura_valida_continua_passando(self, ambiente):
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.fundo_editorial = "cosmograph"
            await db.commit()

        desenho = await servico.plano_desenhavel("s1")

        assert desenho["fundo_editorial"] == "cosmograph"

    @pytest.mark.asyncio
    async def test_a_previa_e_o_arquivo_leem_a_mesma_textura(self, ambiente):
        """Divergir aqui e a D-549 de novo: a tela mostra um fundo, o MP4 sai com outro."""
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.fundo_editorial = "verdeProfundo"
            await db.commit()

        desenho = await servico.plano_desenhavel("s1")
        render = await servico.resolver_para_render("s1")

        assert desenho["fundo_editorial"] == render["fundo_editorial"]


class TestPalcoPadraoDoCorte:
    """D-570: o corte tem um palco, e o short so decide o que quer mudar.

    "Tem que ter uma definicao que atinja todos os cortes por default, e dai eu
    posso customizar cada um." A heranca e VIVA: resolvida na leitura, nunca
    materializada na gravacao — copiar congelaria o palco do dia em que foi
    escolhido, e trocar o padrao viraria uma operacao sem efeito no que existe.
    """

    def test_o_short_que_nao_decidiu_usa_o_do_corte(self):
        herdado = servico.com_palco_do_corte(
            {"arranjo": "", "fundo": "", "legenda_cor": ""},
            {"arranjo": "dividida_empilhada", "fundo": "topographic", "legenda_cor": "#2f5f43"},
        )

        assert herdado == {
            "arranjo": "dividida_empilhada",
            "fundo": "topographic",
            "legenda_cor": "#2f5f43",
        }

    def test_o_que_o_short_decidiu_vence(self):
        """O customizado fica INTOCADO — e essa a metade que faz a heranca servir."""
        herdado = servico.com_palco_do_corte(
            {"arranjo": "cheia", "fundo": ""},
            {"arranjo": "dividida_empilhada", "fundo": "cosmograph"},
        )

        assert herdado["arranjo"] == "cheia"
        assert herdado["fundo"] == "cosmograph"

    def test_campo_a_campo_e_nao_tudo_ou_nada(self):
        """Mexer no arranjo de um trecho nao pode custar a ele o resto do palco."""
        herdado = servico.com_palco_do_corte(
            {"arranjo": "cheia", "ajustes": {}, "legenda_fonte": ""},
            {"arranjo": "dividida", "ajustes": {"pessoa": {"x": 1}}, "legenda_fonte": "Anton"},
        )

        assert herdado["arranjo"] == "cheia"
        assert herdado["ajustes"] == {"pessoa": {"x": 1}}
        assert herdado["legenda_fonte"] == "Anton"

    def test_corte_sem_palco_padrao_nao_muda_nada(self):
        proprio = {"arranjo": "cheia", "fundo": "hud-forte"}

        assert servico.com_palco_do_corte(proprio, None) == proprio
        assert servico.com_palco_do_corte(proprio, {}) == proprio

    def test_o_gancho_nao_herda_mais_do_palco(self):
        """D-594: a aparencia do gancho tem preset proprio.

        O palco cuida da tela; o preset de gancho cuida do letreiro. Se alguem
        devolver `gancho_*` a CAMPOS_HERDADOS por simetria, o mesmo trecho passa
        a ter dois donos para a cor — e o que vencer vai depender da ordem.
        """
        herdado = servico.com_palco_do_corte(
            {"gancho_cor": "", "gancho_tela": ""},
            {"gancho_cor": "#facc15", "gancho_tela": "o juro te come"},
        )

        assert herdado["gancho_cor"] == ""
        assert herdado["gancho_tela"] == ""


class TestGanchoPadrao:
    """D-594: o gancho padrao do corte chega ao plano, e trecho customizado vence."""

    @staticmethod
    async def _com_preset_de_gancho(ambiente, payload: dict) -> None:
        async with ambiente() as db:
            db.add(
                LayoutPreset(
                    id="gancho-1",
                    nome="Amarelo com caixa",
                    tipo="gancho_short",
                    payload=json.dumps(payload),
                )
            )
            await db.commit()

    @pytest.mark.asyncio
    async def test_o_trecho_que_nao_decidiu_usa_o_gancho_do_corte(self, ambiente):
        await self._com_preset_de_gancho(
            ambiente,
            {"cor": "#facc15", "realce": "caixa", "fonte": "Anton", "tamanho": 1.2, "duracao": 3},
        )
        await servico.escolher_gancho_padrao("c1", "gancho-1")

        plano = await servico.plano_desenhavel("s1")

        assert plano["gancho_cor"] == "#facc15"
        assert plano["gancho_realce"] == "caixa"
        assert plano["gancho_fonte"] == "Anton"
        assert plano["gancho_tamanho"] == 1.2
        assert plano["gancho_ate_seg"] == 3.0

    @pytest.mark.asyncio
    async def test_o_trecho_customizado_vence_e_seguir_o_padrao_o_libera(self, ambiente):
        await self._com_preset_de_gancho(ambiente, {"cor": "#facc15", "realce": "caixa"})
        await servico.escolher_gancho_padrao("c1", "gancho-1")
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.gancho_tela = "o juro te come"
            short.gancho_cor = "#ff5a72"
            await db.commit()

        assert (await servico.plano_desenhavel("s1"))["gancho_cor"] == "#ff5a72"
        assert (await servico.descrever_gancho_padrao("c1"))["customizados"] == 1

        resultado = await servico.seguir_gancho_padrao_em_todos("c1")

        assert resultado["liberados"] == 1
        assert (await servico.plano_desenhavel("s1"))["gancho_cor"] == "#facc15"
        async with ambiente() as db:
            assert (await db.get(Short, "s1")).gancho_tela == "o juro te come"

    @pytest.mark.asyncio
    async def test_preset_de_palco_nao_serve_de_gancho(self, ambiente):
        with pytest.raises(LookupError):
            await servico.escolher_gancho_padrao("c1", "pre-1")


class TestGanchoPadraoDoCanal:
    """D-901: o corte que não escolheu gancho herda o padrão do canal."""

    @pytest.fixture
    def canal(self, ambiente, monkeypatch, tmp_path):
        from app.services import gancho_padrao_do_canal

        monkeypatch.setattr(
            gancho_padrao_do_canal, "_banco_e_canal", lambda: (tmp_path / "settings.db", "meu")
        )
        monkeypatch.setattr(gancho_padrao_do_canal, "AsyncSessionLocal", ambiente)
        return gancho_padrao_do_canal

    @pytest.mark.asyncio
    async def test_corte_sem_gancho_proprio_usa_o_do_canal(self, ambiente, canal):
        await TestGanchoPadrao._com_preset_de_gancho(
            ambiente, {"cor": "#facc15", "realce": "caixa"}
        )
        await canal.escolher("gancho-1")

        plano = await servico.plano_desenhavel("s1")
        descricao = await servico.descrever_gancho_padrao("c1")

        assert plano["gancho_cor"] == "#facc15"
        # O corte continua "sem escolha própria" — é a herança, não uma cópia.
        assert descricao["gancho_padrao"] == ""
        assert (descricao["nome"], descricao["payload"]["cor"]) == ("Amarelo com caixa", "#facc15")

    @pytest.mark.asyncio
    async def test_o_gancho_do_corte_vence_o_do_canal(self, ambiente, canal):
        await TestGanchoPadrao._com_preset_de_gancho(ambiente, {"cor": "#facc15"})
        async with ambiente() as db:
            db.add(
                LayoutPreset(
                    id="gancho-2", nome="Rosa", tipo="gancho_short", payload='{"cor": "#ff5a72"}'
                )
            )
            await db.commit()
        await canal.escolher("gancho-1")
        await servico.escolher_gancho_padrao("c1", "gancho-2")

        assert (await servico.plano_desenhavel("s1"))["gancho_cor"] == "#ff5a72"

    @pytest.mark.asyncio
    async def test_preset_de_palco_nao_vira_padrao_do_canal(self, canal):
        from app.domain.compartilhado.erros import NaoEncontrado

        with pytest.raises(NaoEncontrado):
            await canal.escolher("pre-1")
        assert canal.ler() == ""


class TestPalcoDeRascunho:
    """D-594: o editor de preset desenha um palco sem gravar no trecho."""

    @pytest.mark.asyncio
    async def test_o_rascunho_substitui_o_palco_e_ignora_o_padrao_do_corte(self, ambiente):
        async with ambiente() as db:
            db.add(
                LayoutPreset(
                    id="palco-1",
                    nome="Padrao",
                    tipo="palco_short",
                    payload=json.dumps({"fundo": "cosmograph", "legenda_cor": "#2f5f43"}),
                )
            )
            await db.commit()
        await servico.escolher_palco_padrao("c1", "palco-1")

        rascunho = await servico.plano_desenhavel("s1", None, {"legenda_cor": "#facc15"})

        assert rascunho["legenda_cor"] == "#facc15"
        assert rascunho["fundo_editorial"] != "cosmograph"
        async with ambiente() as db:
            assert (await db.get(Short, "s1")).legenda_cor == ""

    def test_os_recortes_nao_herdam_campo_a_campo(self):
        """Eles herdam REGIAO A REGIAO, em `regioes_do_short`. Campo a campo, um
        padrao com so a pessoa apagaria a tela que o corte ja tinha marcado."""
        herdado = servico.com_palco_do_corte(
            {"arranjo": ""}, {"arranjo": "cheia", "recortes": {"pessoa": {"x": 9}}}
        )

        assert "recortes" not in herdado


class TestRecortesDoPalcoPadrao:
    """O palco padrao do corte leva as JANELAS junto, e nao so a aparencia.

    "Se eu altero os padroes do corte, e para todos os shorts ficarem com o
    padrao selecionado." Sem os recortes do padrao, num corte nunca posicionado
    o trecho que ninguem tocou saia sem palco — e trocar o padrao nao mudava
    nada na tela.
    """

    PESSOA = {"x": 50, "y": 60, "w": 400, "h": 300}

    @staticmethod
    async def _com_padrao(ambiente, payload: dict) -> None:
        async with ambiente() as db:
            db.add(
                LayoutPreset(
                    id="palco-1", nome="Padrao", tipo="palco_short", payload=json.dumps(payload)
                )
            )
            await db.commit()
        await servico.escolher_palco_padrao("c1", "palco-1")

    @pytest.mark.asyncio
    async def test_corte_sem_regiao_ganha_palco_pelo_padrao(self, ambiente):
        await self._com_padrao(ambiente, {"arranjo": "cheia", "recortes": {"pessoa": self.PESSOA}})

        plano = await servico.plano_desenhavel("s1")

        assert plano["recortes"]
        assert plano["origem"] == servico.ORIGEM_PALCO_PADRAO
        assert plano["arranjo"] == "cheia"

    @pytest.mark.asyncio
    async def test_o_catalogo_de_arranjos_segue_as_regioes_do_trecho(self, ambiente):
        """O modal desabilitava todos os arranjos: julgava pelas regioes do CORTE."""
        await self._com_padrao(ambiente, {"recortes": {"pessoa": self.PESSOA}})

        plano = await servico.plano_desenhavel("s1")
        cheia = next(a for a in plano["arranjos"] if a["chave"] == "cheia")

        assert cheia["possivel"] is True

    @pytest.mark.asyncio
    async def test_o_padrao_cobre_so_as_regioes_que_traz(self, ambiente):
        await servico.escolher_preset("c1", "pre-1")
        await self._com_padrao(ambiente, {"recortes": {"pessoa": self.PESSOA}})

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["regioes"]["pessoa"] == self.PESSOA
        assert resolvido["regioes"]["tela"]["x"] == TELA["x"]

    @pytest.mark.asyncio
    async def test_o_plano_mostra_todas_as_regioes_e_nao_so_as_do_arranjo(self, ambiente):
        """Em tela cheia o plano recorta uma janela so; o editor precisa ver as duas."""
        await servico.escolher_preset("c1", "pre-1")
        async with ambiente() as db:
            (await db.get(Short, "s1")).arranjo_palco = "cheia"
            await db.commit()

        plano = await servico.plano_desenhavel("s1")

        assert len(plano["recortes"]) == 1
        assert set(plano["regioes"]) == {"pessoa", "tela"}

    @pytest.mark.asyncio
    async def test_o_recorte_do_trecho_vence_o_do_padrao(self, ambiente):
        outro = {"x": 100, "y": 100, "w": 400, "h": 300}
        await self._com_padrao(ambiente, {"recortes": {"pessoa": self.PESSOA}})
        async with ambiente() as db:
            (await db.get(Short, "s1")).recortes_palco = json.dumps({"pessoa": outro})
            await db.commit()

        resolvido = await servico.resolver_para_render("s1")

        assert resolvido["regioes"]["pessoa"] == outro
        assert resolvido["origem"] == servico.ORIGEM_RECORTE_DO_SHORT

    @pytest.mark.asyncio
    async def test_seguir_o_padrao_libera_o_trecho_e_preserva_o_gancho(self, ambiente):
        """Aplicar o preset no trecho COPIA os valores: ele parece seguir, mas
        congelou. `fazer todos seguirem` o solta, sem encostar no gancho."""
        await self._com_padrao(ambiente, {"legenda_cor": "#2f5f43"})
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            short.legenda_cor = "#facc15"
            short.palco_short_preset = "palco-1"
            short.gancho_tela = "o juro te come"
            await db.commit()

        assert (await servico.descrever_palco_padrao("c1"))["customizados"] == 1

        resultado = await servico.seguir_palco_padrao_em_todos("c1")

        assert resultado["liberados"] == 1
        assert (await servico.descrever_palco_padrao("c1"))["customizados"] == 0
        assert (await servico.plano_desenhavel("s1"))["legenda_cor"] == "#2f5f43"
        async with ambiente() as db:
            short = await db.get(Short, "s1")
            assert short.gancho_tela == "o juro te come"
            assert short.palco_short_preset == ""
