"""Navegação da Vigoria (Fase 8D), feita com st.page_link em vez do menu do Streamlit.

app.py chama st.navigation(..., position="hidden") e depois `desenhar`, antes de correr a
página. Um só contentor serve os dois tamanhos (estilos.css, pelas chaves):
- telemóvel (até 768 px): barra fixa no fundo, Início · Plano · Progresso · Conta;
- computador: no topo, à direita do logotipo, Início · Plano · Progresso · Conta ▾.
«Conta» abre um menu (st.popover) com A minha conta, Ajuda, Privacidade e Terminar sessão.
Sem o CSS, as ligações ficam numa fila no topo da página e continuam a funcionar.

A página atual marca-se aqui (chave nav_ativo_*), não por CSS: o st.navigation devolve-a.
O menu «Conta» fecha-se ao mudar de página (26/11/2026): antes ficava aberto por cima da
página escolhida, sobretudo no telemóvel. Tem uma chave por página (27/11/2026): fechá-lo
por código não chegava, porque o navegador guardava «aberto» e reenviava-o no clique
seguinte (por exemplo, «Simular o envio de hoje» na Gestão), voltando a abri-lo.
"""

from collections.abc import Mapping

import streamlit as st
from streamlit.navigation.page import StreamlitPage

from paginas import componentes, comum
from paginas import textos as t

ICONES = {
    "inicio": ":material/home:",
    "plano": ":material/description:",
    "progresso": ":material/monitoring:",
    "ajuda": ":material/help:",
    "conta": ":material/person:",
    "privacidade": ":material/policy:",
    "sair": ":material/logout:",
    "gestao": ":material/insights:",
}
PRINCIPAIS = ("inicio", "plano", "progresso")  # a Ajuda está no menu «Conta»
NO_MENU_CONTA = ("conta", "gestao", "ajuda", "privacidade", "sair")  # gestão: só administração
MENU_CONTA = "nav_conta_menu"  # prefixo da chave do st.popover (ver menu_conta)
ULTIMA_PAGINA = "nav_ultima_pagina"
# Chaves com este prefixo são resultados que só valem enquanto se está na página (por
# exemplo, a simulação da Gestão): apagam-se ao mudar de página (27/11/2026).
TEMPORARIO = "temporario_"


def _chave(nome: str, ativa: bool) -> str:
    return f"nav_ativo_{nome}" if ativa else f"nav_{nome}"


def menu_conta(url_path: str) -> str:
    """Chave do menu «Conta» nesta página (a página inicial tem url_path vazio)."""
    return f"{MENU_CONTA}_{url_path or 'inicio'}"


def desenhar(atual: StreamlitPage, paginas: Mapping[str, StreamlitPage] | None) -> None:
    """Topo com o logotipo e a navegação. `paginas` None: sem sessão (só «Entrar»)."""
    with st.container(key="topo", horizontal=True, vertical_alignment="center", gap="small"):
        st.html(componentes.marca(t.MARCA, t.ASSINATURA), width="content")
        if paginas is None:
            if st.button(t.ENTRAR_CURTO, icon=":material/login:", key="topo_entrar"):
                comum.pedir_login()
            return
        ativa = next((n for n, p in paginas.items() if p.url_path == atual.url_path), None)
        if st.session_state.get(ULTIMA_PAGINA) != atual.url_path:
            for chave in [c for c in st.session_state if str(c).startswith(TEMPORARIO)]:
                del st.session_state[chave]
        st.session_state[ULTIMA_PAGINA] = atual.url_path
        with st.container(key="barra_nav", horizontal=True, vertical_alignment="center", gap=None):
            for nome in PRINCIPAIS:
                with st.container(key=_chave(nome, nome == ativa)):
                    st.page_link(paginas[nome], label=t.NAV[nome], icon=ICONES[nome])
            conta_ativa = ativa in NO_MENU_CONTA
            with (
                st.container(key=_chave("conta", conta_ativa)),
                # Chave nova em cada página: o menu começa sempre fechado.
                st.popover(
                    t.NAV["conta"],
                    icon=ICONES["conta"],
                    key=menu_conta(atual.url_path),
                    on_change="rerun",
                ),
            ):
                for nome in (n for n in NO_MENU_CONTA if n in paginas):
                    st.page_link(
                        paginas[nome], label=t.PAGINAS[nome], icon=ICONES[nome], width="stretch"
                    )
