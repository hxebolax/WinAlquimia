"""Fabrica un ejecutable de 64 bits de 1,5 KB que no hace nada: espera a que le cierren la entrada y termina.

NVDA arranca siempre un auxiliar de 32 bits para leer programas de 32 bits, y da por imposible seguir si no arranca. El
instalador de Windows y Windows PE no admiten programas de 32 bits, así que ahí el auxiliar no puede existir ni hace falta. En
la copia de NVDA que va en la imagen se pone este en su lugar. Se genera aquí, byte a byte, para no depender de un compilador.
"""
from __future__ import annotations

import struct


def ejecutable() -> bytes:
	"""El archivo .exe completo: subsistema gráfico (así no abre ninguna consola) y tres funciones de kernel32."""
	base, texto, datos = 0x140000000, 0x1000, 0x2000
	funciones = (b"GetStdHandle", b"ReadFile", b"ExitProcess")
	# sección de datos: directorio de importación, tablas, nombres y un byte para leer
	tabla = 40
	directa = tabla + 8 * 4
	nombres = directa + 8 * 4
	sitios, cuerpo = [], b""
	for f in funciones:
		sitios.append(datos + nombres + len(cuerpo))
		cuerpo += b"\0\0" + f + b"\0" + (b"" if len(f) % 2 else b"\0")
	dll = datos + nombres + len(cuerpo)
	cuerpo += b"kernel32.dll\0\0"
	hueco = datos + nombres + len(cuerpo)
	cuerpo += b"\0" * 8
	filas = b"".join(struct.pack("<Q", s) for s in sitios) + bytes(8)
	importa = struct.pack("<IIIII", datos + tabla, 0, 0, dll, datos + directa) + bytes(20)
	d = importa + filas + filas + cuerpo

	c = bytearray(b"\x48\x83\xec\x48")                                # sub rsp, 48h

	def llama(cual: int) -> None:
		c.extend(b"\xff\x15" + struct.pack("<i", datos + directa + 8 * cual - (texto + len(c) + 6)))
	c += b"\xb9" + struct.pack("<i", -10)                             # mov ecx, STD_INPUT_HANDLE
	llama(0)
	c += b"\x48\x89\xc3"                                              # mov rbx, rax
	bucle = len(c)
	c += b"\x48\x89\xd9"                                              # mov rcx, rbx
	c += b"\x48\x8d\x15" + struct.pack("<i", hueco - (texto + len(c) + 7))   # lea rdx, [hueco]
	c += b"\x41\xb8\x01\0\0\0"                                        # mov r8d, 1
	c += b"\x4c\x8d\x4c\x24\x30"                                      # lea r9, [rsp+30h]
	c += b"\x48\xc7\x44\x24\x20\0\0\0\0"                              # mov qword [rsp+20h], 0
	llama(1)
	c += b"\x85\xc0\x74\x07"                                          # test eax, eax ; jz fin
	c += b"\x83\x7c\x24\x30\0"                                        # cmp dword [rsp+30h], 0
	c += b"\x75" + struct.pack("<b", bucle - (len(c) + 2))            # jnz bucle
	c += b"\x31\xc9"                                                  # fin: xor ecx, ecx
	llama(2)

	def sector(b: bytes) -> bytes:
		return b + bytes(-len(b) % 0x200)
	c_, d_ = sector(bytes(c)), sector(d)
	dos = b"MZ" + bytes(58) + struct.pack("<I", 0x40)
	coff = b"PE\0\0" + struct.pack("<HHIIIHH", 0x8664, 2, 0, 0, 0, 240, 0x22)
	opcional = struct.pack("<HBBIIIII", 0x20B, 14, 0, len(c_), len(d_), 0, texto, texto)
	opcional += struct.pack("<QIIHHHHHHIIIIHHQQQQII", base, 0x1000, 0x200, 6, 0, 0, 0, 6, 0, 0, 0x3000, 0x200, 0, 2, 0x8100, 0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
	opcional += b"".join(struct.pack("<II", *((datos, 40) if i == 1 else (0, 0))) for i in range(16))
	secciones = struct.pack("<8sIIIIIIHHI", b".text", len(c), texto, len(c_), 0x200, 0, 0, 0, 0, 0x60000020)
	secciones += struct.pack("<8sIIIIIIHHI", b".data", len(d), datos, len(d_), 0x200 + len(c_), 0, 0, 0, 0, 0xC0000040)
	return sector(dos + coff + opcional + secciones) + c_ + d_
