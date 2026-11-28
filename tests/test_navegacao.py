"""Navegação (Fase 8D: barra própria) e rodapé, sem browser (AppTest).

O menu verifica-se com um espião sobre st.navigation (o AppTest não expõe as secções); os
endereços, com as páginas que a app regista.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from paginas import textos as t
from vigoria import config
from vigoria.config import obter_configuracao

RAIZ = Path(__file__).resolve().parents[1]
APP = str(RAIZ / "app.py")
BARRA = ["Início", "Plano", "Progresso"]  # a Ajuda está no menu «Conta»
MENU_CONTA = ["A minha conta", "Ajuda", "Privacidade", "Terminar sessão"]
OCULTAS = {"privacidade", "cancelar-lembretes"}


@pytest.fixture
def menu(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Cada chamada a st.navigation: (páginas, argumentos com nome)."""
    vistos: list[Any] = []
    original: Callable[..., Any] = st.navigation

    def espiao(paginas: Any, **kwargs: Any) -> Any:
        vistos.append((paginas, kwargs))
        return original(paginas, **kwargs)

    monkeypatch.setattr(st, "navigation", espiao)
    return vistos


@pytest.fixture
def com_sessao(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Utilizador local fictício e uma base SQLite nova (como em test_paginas_conta.py)."""
    monkeypatch.setenv("VIGORIA_PROVEDOR_LLM", "simulado")
    monkeypatch.setenv("VIGORIA_PROVEDOR_RESERVA", "")
    monkeypatch.setenv("AMBIENTE", "local")
    monkeypatch.setenv("VIGORIA_UTILIZADOR_LOCAL", "1")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'vigoria.db'}")
    obter_configuracao.cache_clear()
    yield
    obter_configuracao.cache_clear()


@pytest.fixture
def sem_sessao(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VIGORIA_UTILIZADOR_LOCAL", "0")
    monkeypatch.setattr(config, "obter_auth0", lambda: None)
    obter_configuracao.cache_clear()
    yield
    obter_configuracao.cache_clear()


def _rodape(at: AppTest) -> tuple[list[str], str]:
    rodape = at.get_by_key("rodape")
    ligacoes = [p.proto.label for p in rodape.get("page_link")]
    texto = "\n".join(m.value for m in rodape.markdown)
    return ligacoes, texto


def _ligacoes(at: AppTest, chave: str) -> list[str]:
    return [p.proto.label for p in at.get_by_key(chave).get("page_link")]


def test_com_sessao_barra_com_o_menu_conta(menu: list[Any], com_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    # O menu do Streamlit fica escondido: a navegação é a de paginas/navegacao.py.
    paginas, opcoes = menu[-1]
    assert opcoes["position"] == "hidden"
    assert {p.url_path for p in paginas} >= {"questionario", "plano", "conta", "sair"} | OCULTAS
    # Barra: Início, Plano e Progresso; «Conta» abre A minha conta, Ajuda, Privacidade e
    # Terminar sessão.
    assert _ligacoes(at, "barra_nav") == [*BARRA, *MENU_CONTA]
    assert _ligacoes(at, "nav_conta_menu_inicio") == MENU_CONTA
    assert "Questionário" not in _ligacoes(at, "barra_nav")


@pytest.mark.parametrize(
    ("pagina", "ativa"),
    [
        ("paginas/inicio.py", "inicio"),
        ("paginas/plano.py", "plano"),
        ("paginas/progresso.py", "progresso"),
        ("paginas/ajuda.py", "conta"),
        ("paginas/conta.py", "conta"),
        ("paginas/privacidade.py", "conta"),
    ],
)
def test_pagina_atual_marcada_na_barra(pagina: str, ativa: str, com_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page(pagina).run()
    assert not at.exception
    ativas = [
        n
        for n in ("inicio", "plano", "progresso", "ajuda", "conta")
        if _tem_chave(at, f"nav_ativo_{n}")
    ]
    assert ativas == [ativa]


def test_questionario_sem_pagina_ativa_na_barra(com_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("paginas/questionario.py").run()
    assert not any(
        _tem_chave(at, f"nav_ativo_{n}") for n in ("inicio", "plano", "progresso", "ajuda", "conta")
    )


def _tem_chave(at: AppTest, chave: str) -> bool:
    try:
        at.get_by_key(chave)
    except KeyError:
        return False
    return True


def test_sem_sessao_so_inicio_e_entrar(menu: list[Any], sem_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    paginas, opcoes = menu[-1]
    assert opcoes["position"] == "hidden"
    assert [p.url_path for p in paginas if p.visibility != "hidden"] == ["", "ajuda"]
    # Escondidas: as de sempre e, desde 26/11/2026, as que pedem para entrar (ligação do lembrete).
    escondidas = {p.url_path for p in paginas if p.visibility == "hidden"}
    assert escondidas == OCULTAS | {"questionario", "plano", "progresso", "conta"}
    assert not _tem_chave(at, "barra_nav")
    assert at.button(key="topo_entrar").label == "Entrar"
    assert "Entrar ou criar conta" in [b.label for b in at.button]


def _ocultas_abrem(at: AppTest) -> set[str]:
    enderecos = {info["url_pathname"] for info in at._registered_pages.values()}
    assert enderecos >= OCULTAS
    at.switch_page("paginas/privacidade.py").run()
    assert not at.exception
    assert at.title[0].value == "Política de privacidade"
    return enderecos


def test_paginas_ocultas_abrem_pelo_endereco_com_sessao(com_sessao: None) -> None:
    assert "sair" in _ocultas_abrem(AppTest.from_file(APP, default_timeout=30).run())


def test_paginas_ocultas_abrem_pelo_endereco_sem_sessao(sem_sessao: None) -> None:
    assert "sair" not in _ocultas_abrem(AppTest.from_file(APP, default_timeout=30).run())


@pytest.mark.parametrize(
    "pagina",
    [
        "paginas/inicio.py",
        "paginas/questionario.py",
        "paginas/plano.py",  # sem plano: para a meio, com comum.parar()
        "paginas/progresso.py",  # idem
        "paginas/conta.py",
        "paginas/ajuda.py",
        "paginas/privacidade.py",
    ],
)
def test_rodape_em_todas_as_paginas(pagina: str, com_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page(pagina).run()
    assert not at.exception
    ligacoes, texto = _rodape(at)
    assert ligacoes == ["Privacidade", "Ajuda"]
    assert "[geral@vigoria.pt](mailto:geral@vigoria.pt)" in texto


def test_rodape_sem_sessao(sem_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert _rodape(at)[0] == ["Privacidade", "Ajuda"]


def test_consentimento_com_a_privacidade_so_nos_termos_e_no_rodape(com_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("paginas/questionario.py").run()
    assert "Privacidade" in _rodape(at)[0]
    # A política abre-se numa janela, no botão por baixo da caixa (28/11/2026).
    assert t.POLITICA_ABRIR in [b.label for b in at.button]
    assert "Ler a política de privacidade" not in [p.proto.label for p in at.get("page_link")]


def test_mensagens_sem_menu_tem_o_contacto() -> None:
    assert t.SO_POR_CONVITE == (
        "A Vigoria está em fase de testes, apenas por convite. Se quiser participar, escreva "
        "para geral@vigoria.pt."
    )
    assert t.BD_INDISPONIVEL.endswith("Se o problema continuar, escreva para geral@vigoria.pt.")


def _pedir_entrada_no_progresso() -> None:
    from paginas import comum

    comum.pedir_entrada("progresso")


def test_sem_sessao_o_progresso_pede_para_entrar(sem_sessao: None) -> None:
    """A ligação do lembrete (/progresso) no navegador do Gmail, sem sessão (26/11/2026):
    antes, «Page not found»; agora, o pedido para entrar."""
    at = AppTest.from_function(_pedir_entrada_no_progresso).run()
    assert not at.exception
    assert at.title[0].value == t.PAGINAS["progresso"]
    assert at.info[0].value == t.ENTRAR_PRIMEIRO.format(pagina=t.PAGINAS["progresso"])
    assert [b.label for b in at.button] == [t.ENTRAR]


def test_sem_sessao_os_enderecos_com_sessao_existem(sem_sessao: None) -> None:
    from pathlib import Path

    codigo = (Path(APP)).read_text("utf-8")
    assert 'PAGINAS_COM_SESSAO = ("questionario", "plano", "progresso", "conta")' in codigo
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception  # registar as páginas sem sessão não parte o arranque


def test_menu_conta_fecha_ao_mudar_de_pagina(com_sessao: None) -> None:
    """No telemóvel, o menu «Conta» ficava aberto por cima da página escolhida (26/11/2026)."""
    from paginas import navegacao

    # Cada página tem a sua chave (27/11/2026): o estado «aberto» que o navegador guardou
    # na página anterior já não reabre o menu no clique seguinte.
    inicio, ajuda = navegacao.menu_conta(""), navegacao.menu_conta("ajuda")
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.session_state[inicio] = True  # a pessoa abriu o menu
    at.run()
    assert at.session_state[inicio] is True  # na mesma página, fica aberto
    at.switch_page("paginas/ajuda.py").run()
    assert not at.exception
    assert at.session_state[ajuda] is False
    at.run()  # outro clique na Ajuda: continua fechado
    assert at.session_state[ajuda] is False


def _html(at: AppTest) -> str:
    return "\n".join(h.proto.body for h in at.get("html"))


def test_duracao_do_questionario_so_com_sessao(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sem_sessao: None
) -> None:
    """A frase «demora cerca de 10 minutos…» só aparece depois de entrar (28/11/2026)."""
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert t.INICIO_DURACAO not in _html(at)
    monkeypatch.setenv("VIGORIA_UTILIZADOR_LOCAL", "1")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'vigoria.db'}")
    obter_configuracao.cache_clear()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert t.INICIO_DURACAO in _html(at)


def test_assinatura_por_baixo_do_logotipo(sem_sessao: None) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert f'<p class="v-assinatura">{t.ASSINATURA}</p>' in _html(at)
