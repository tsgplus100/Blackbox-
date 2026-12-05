# LIV: máquinas USR de Machinedrum (MDX X.20) que procesan la entrada de audio en vivo

Basadas en las máquinas RAM de [murdenihcam](https://github.com/murdenihcam/murdenihcam-usr-machines)
(RAM-PS, RAM-GR, RAM-ST). Esas máquinas graban **la salida master** (`MAIN_OUTPUT`, símbolos ABI 4 y 5)
en un slot RAM y la procesan. Las LIV hacen lo mismo con **las entradas IN A / IN B** (`AUDIO_INPUT`,
símbolos ABI 2 y 3 del estándar MDS 1.1), así que procesan lo que entra por las entradas en tiempo real
y nunca oyen la mezcla: ni las otras pistas ni a sí mismas.

> **Estado: sin ensamblar, sin certificar y sin probar en hardware.** El código está escrito y revisado a
> mano, pero en este entorno no se pudo compilar la cadena de herramientas (ensamblador DSP56300 y
> certificador MDS). Compílalo con `build.sh` (abajo) antes de instalar nada. Como con cualquier
> máquina USR: haz copia de seguridad, y es bajo tu propio riesgo.

## Las máquinas

Tres efectos, cada uno en tres variantes según la entrada (categoría `LIV` en EDIT KIT):

| Máquina | A | B | A+B (mono) | Basada en |
|---|---|---|---|---|
| LIVE PITCH: pitch shifter de dos voces | LIV-PA | LIV-PB | LIV-PM | RAM-PS |
| LIVE GRAN: delay granular / congelador | LIV-GA | LIV-GB | LIV-GM | RAM-GR |
| LIVE STRETCH: grabador + time-stretch | LIV-SA | LIV-SB | LIV-SM | RAM-ST |

Los parámetros son los de los originales (ver el
[README de murdenihcam](https://github.com/murdenihcam/murdenihcam-usr-machines#5-ram-granular)),
con estas diferencias:

- **Fuente**: la entrada elegida, no el master. A+B es `(A + B) / 2`, igual que los originales mezclaban L y R.
- **LIVE PITCH**: ya no hay la espiral automática de RAM-PS (su propia salida volvía por el master);
  la única realimentación es FB. Suena más limpio a niveles altos de pista.
- **LIVE STRETCH**: MREC existía para que RAM-ST no se grabara a sí mismo por el master. En la entrada
  eso no pasa, así que aquí MREC es solo "grabar con la salida silenciada".
- **La señal seca no sale por estas máquinas.** Si quieres seco + efecto, pon en otra pista una
  máquina INP-GA / INP-GB (la entrada sin procesar).
- Todas las fuentes van "detrás" de la entrada 48 muestras (~1 ms), lo que marca el estándar MDS.

Requisitos y límites (iguales que las máquinas RAM de murdenihcam):

- MD **UW** con MDX X.20 (necesitan los slots RAM: R1–R4 en MKII, R1–R2 en MKI). Comparten esos slots,
  por orden de llegada, con RAM-R y otras máquinas RAM; las de más se quedan en silencio.
- Al asignarla, el slot se borra primero: ~0,2–0,7 s de silencio.

## Cómo está hecho

El cambio es pequeño y está aislado en `shared/`:

- `in_ring.inc`: constantes y la macro `IN_MONO` (lee un par A/B del anillo y da una muestra mono según
  `IN_SRC`: 0 = A, 1 = B, 2 = A+B).
- `in_init.inc` (en INIT): guarda la posición actual del anillo de entrada en `X:(r6+0)`.
- `in_step.inc` (al principio de RENDER, antes de `ram_ring.inc`): este bloque empieza 96 palabras
  detrás de la posición guardada; la posición avanza 64. Va antes de cualquier salida temprana de
  RENDER, para que la máquina siga sincronizada con la entrada aunque el slot se esté borrando o falte.
- `in_block.inc`: donde los originales buscaban el bloque del master, da la dirección del bloque de
  entrada. Como el anillo de entrada sí puede dar la vuelta dentro de un bloque (el del master no),
  el bucle de lectura usa direccionamiento modular (`M5 = $FF`).

En cada máquina (`LIV-*/live_*.asm56k`) solo cambian: INIT (+`in_init.inc`), el inicio de RENDER
(+`in_step.inc`) y el bucle de captura (`in_block.inc` + `IN_MONO` en lugar de leer el master).
El JSON cambia los imports 4/5 por 3/2/2 y declara 2 palabras de memoria X.
`make_variant.py` genera el JSON y el `.asm` de cada variante (A, B, M).

## Compilar

Misma cadena que murdenihcam:

- `asm56300` y `cldlod` de Motorola/Freescale (Windows; en macOS/Linux con wine).
- [mds-tools](https://github.com/jmamma/mds-tools) compilado (`mds_pack.py`, `mds_to_syx.py`, `mds-certifier`).

```sh
DSP_TOOLS=/ruta/DSP56300Tools/clas MDS_TOOLS=/ruta/mds-tools ./build.sh           # las nueve
DSP_TOOLS=... MDS_TOOLS=... ./build.sh LIV-PS M --quick                           # una, prueba rápida
```

Los `.syx` salen en `syx/`. El certificador mide los ciclos y los graba en el paquete; deberían quedar
muy cerca de los originales (el bucle de captura es igual; se añaden unas diez instrucciones por bloque).

## Instalar

1. FUNC+GLOBAL → FILE → MACHINE MGR, elige un slot vacío, RECV.
2. Envía el `.syx` (SysEx Librarian o similar).
3. KIT → EDIT: categoría `LIV`.
4. Conecta tu fuente a IN A y/o IN B y ajusta su nivel.

## Licencia

GPL v3 o posterior (`LICENSE`), como el original: las máquinas son trabajo derivado de las de
murdenihcam, Copyright (C) 2026 murdenihcam. Los cambios para la entrada en vivo se publican bajo la
misma licencia. No afiliado con murdenihcam ni con MDX.
