"""Imagem de pré-visualização dos links (WhatsApp, Facebook, LinkedIn), só em desenvolvimento.

Gera pwa/partilha.png (600×600): o símbolo da Vigoria sobre o fundo petróleo, sem texto. O
WhatsApp mostra-a em quadrado à esquerda; o título, a assinatura e o domínio ficam à direita
(etiquetas em src/vigoria/pwa.py). Ao mudar a imagem, subir o ?v= de IMAGEM_PARTILHA.

Uso (PowerShell, na raiz do projeto): python scripts/gerar_imagem_partilha.py
"""

from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parents[1]
ORIGEM = RAIZ / "static" / "icones" / "icone-512.png"
DESTINO = RAIZ / "pwa" / "partilha.png"
LADO = 600
FUNDO = (0x12, 0x3F, 0x45, 255)  # petróleo profundo, a cor de fundo do próprio ícone


def principal() -> None:
    icone = Image.open(ORIGEM).convert("RGBA").resize((LADO, LADO), Image.Resampling.LANCZOS)
    tela = Image.new("RGBA", (LADO, LADO), FUNDO)  # enche os cantos transparentes do ícone
    tela.alpha_composite(icone)
    tela.convert("RGB").save(DESTINO, optimize=True)
    print(f"  {DESTINO.relative_to(RAIZ).as_posix()}")


if __name__ == "__main__":
    principal()
