"""Dibuja el icono de WinAlquimia: un matraz con las cuatro hojas de una ventana dentro.

``python tools/crear_icono.py`` crea ``data/icons/app.ico`` con todos los tamaños que usa Windows. Cada uno se dibuja aparte, no
se encoge el grande: en los pequeños el trazo es más grueso y así se distinguen. No abre ninguna ventana.
"""
from __future__ import annotations

import io
import struct
import sys
from pathlib import Path

import wx

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "data" / "icons" / "app.ico"
TAMANOS = (16, 20, 24, 32, 40, 48, 64, 128, 256)
FONDO = ((24, 78, 168), (10, 38, 96))
HOJAS = ((255, 185, 0), (127, 219, 90), (74, 199, 255), (255, 118, 92))


def dibujar(lado: int) -> wx.Image:
	"""En un cuadro de 100 por 100, ampliado al tamaño que toque."""
	mapa = wx.Bitmap.FromRGBA(lado, lado, 0, 0, 0, 0)
	dc = wx.MemoryDC(mapa)
	g = wx.GraphicsContext.Create(dc)
	g.SetAntialiasMode(wx.ANTIALIAS_DEFAULT)
	g.Scale(lado / 100, lado / 100)
	g.SetPen(wx.NullPen)
	g.SetBrush(g.CreateLinearGradientBrush(0, 0, 0, 100, wx.Colour(*FONDO[0]), wx.Colour(*FONDO[1])))
	g.DrawRoundedRectangle(1, 1, 98, 98, 20)
	# El matraz: cuello, hombros y base redondeada
	trazo = 9 if lado <= 24 else 7 if lado <= 48 else 5.5
	m = g.CreatePath()
	m.MoveToPoint(40, 16)
	m.AddLineToPoint(40, 38)
	m.AddLineToPoint(16, 76)
	m.AddCurveToPoint(12, 83, 16, 89, 24, 89)
	m.AddLineToPoint(76, 89)
	m.AddCurveToPoint(84, 89, 88, 83, 84, 76)
	m.AddLineToPoint(60, 38)
	m.AddLineToPoint(60, 16)
	m.CloseSubpath()
	g.SetBrush(wx.Brush(wx.Colour(255, 255, 255, 46)))
	g.FillPath(m)
	# Las cuatro hojas de la ventana, como si fueran el líquido
	hueco = 3 if lado > 32 else 4
	ancho, alto = 18 - hueco / 2, 15 - hueco / 2
	for n, color in enumerate(HOJAS):
		g.SetBrush(wx.Brush(wx.Colour(*color)))
		x, y = 50 - ancho - hueco / 2 if n % 2 == 0 else 50 + hueco / 2, 52 if n < 2 else 52 + alto + hueco
		g.DrawRectangle(x, y, ancho, alto)
	g.SetPen(g.CreatePen(wx.GraphicsPenInfo(wx.Colour(255, 255, 255)).Width(trazo).Join(wx.JOIN_ROUND).Cap(wx.CAP_ROUND)))
	g.StrokePath(m)
	g.StrokeLine(33, 15, 67, 15)
	g.Flush()
	del g
	dc.SelectObject(wx.NullBitmap)
	return mapa.ConvertToImage()


def _cuadro(imagen: wx.Image) -> bytes:
	"""El grande va en PNG; los demás en mapa de bits de 32 bits, que es lo que entienden todos los programas."""
	lado = imagen.GetWidth()
	if lado >= 256:
		salida = io.BytesIO()
		imagen.SaveFile(salida, wx.BITMAP_TYPE_PNG)
		return salida.getvalue()
	color, alfa = bytes(imagen.GetDataBuffer()), bytes(imagen.GetAlphaBuffer())
	filas = []
	for y in range(lado - 1, -1, -1):
		filas += [bytes((color[i * 3 + 2], color[i * 3 + 1], color[i * 3], alfa[i])) for i in range(y * lado, (y + 1) * lado)]
	mascara = b"\0" * ((lado + 31) // 32 * 4 * lado)
	return struct.pack("<IiiHHIIiiII", 40, lado, lado * 2, 1, 32, 0, lado * lado * 4, 0, 0, 0, 0) + b"".join(filas) + mascara


def crear(destino: Path = DESTINO) -> Path:
	cuadros = [_cuadro(dibujar(n)) for n in TAMANOS]
	cabecera, sitio = struct.pack("<HHH", 0, 1, len(cuadros)), 6 + 16 * len(cuadros)
	for lado, datos in zip(TAMANOS, cuadros, strict=True):
		cabecera += struct.pack("<BBBBHHII", lado % 256, lado % 256, 0, 0, 1, 32, len(datos), sitio)
		sitio += len(datos)
	destino.parent.mkdir(parents=True, exist_ok=True)
	destino.write_bytes(cabecera + b"".join(cuadros))
	return destino


if __name__ == "__main__":
	aplicacion = wx.App(False)
	print(f"Creado {crear(Path(sys.argv[1]) if len(sys.argv) > 1 else DESTINO)}")
