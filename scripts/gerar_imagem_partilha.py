"""Imagem de pré-visualização dos links (WhatsApp, Facebook, LinkedIn), só em desenvolvimento.

Gera pwa/partilha.png (1200×630, a proporção pedida pelo Open Graph): o logotipo completo com
a assinatura por baixo, sobre a cor da faixa do topo, como na app. Tudo cabe no quadrado
central (630×630): a miniatura do WhatsApp no computador recorta-o e deita fora os lados.

Uso (PowerShell, na raiz do projeto): python scripts/gerar_imagem_partilha.py
"""

import base64
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[1]
LOGO = RAIZ / "assets" / "marca" / "vigoria_logo.svg"
LETRA = RAIZ / "static" / "fontes" / "atkinson-hyperlegible-next-latin-400-normal.woff2"
DESTINO = RAIZ / "pwa" / "partilha.png"
LARGURA, ALTURA = 1200, 630
FUNDO = "#E5DCCD"  # a faixa do topo da app (paginas/estilos.py, CORES["faixa"])
TEXTO_SECUNDARIO = "#5A6168"  # paginas/estilos.py, CORES["texto_secundario"]
ASSINATURA = "Força · Equilíbrio · Vitalidade"  # paginas/textos.py, ASSINATURA


def _data_uri(caminho: Path, tipo: str) -> str:
    return f"data:{tipo};base64,{base64.b64encode(caminho.read_bytes()).decode('ascii')}"


def html() -> str:
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: Atkinson; src: url({_data_uri(LETRA, "font/woff2")}); }}
html, body {{ margin: 0; width: {LARGURA}px; height: {ALTURA}px; background: {FUNDO}; }}
body {{ display: flex; align-items: center; justify-content: center; }}
.marca {{ display: flex; flex-direction: column; align-items: flex-start; gap: 14px; }}
img {{ height: 140px; }}
p {{ margin: 0 0 0 7px; font-family: Atkinson; font-size: 41px; letter-spacing: .04em;
  color: {TEXTO_SECUNDARIO}; white-space: nowrap; }}
</style></head><body><div class="marca">
<img src="{_data_uri(LOGO, "image/svg+xml")}" alt="">
<p>{ASSINATURA}</p>
</div></body></html>"""


def principal() -> None:
    with sync_playwright() as p:
        navegador = p.chromium.launch(channel="chrome")  # o Chrome instalado
        pagina = navegador.new_page(viewport={"width": LARGURA, "height": ALTURA})
        pagina.set_content(html())
        pagina.evaluate("document.fonts.ready")
        pagina.screenshot(path=str(DESTINO))
        navegador.close()
    print(f"  {DESTINO.relative_to(RAIZ).as_posix()}")


if __name__ == "__main__":
    principal()
