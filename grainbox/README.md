# GRAINBOX sobre JOEBOX: el paquete de la mod

Esta carpeta contiene GRAINBOX como un **agregado** sobre JOEBOX, no como una copia modificada. Cuando salga una
versión nueva de JOEBOX, se aplica este mismo paquete encima y se compila. No hay que portar nada a mano mientras
JOEBOX no cambie las partes del firmware donde GRAINBOX se engancha. Si las cambia, el script lo detecta y avisa
antes de compilar.

Desde GRAINBOX 04 la base es **JOEBOX 2**. GRAINBOX 01–03 (sobre JOEBOX 1) siguen en `src/` y `patches/` de la raíz
del repo, sin cambios.

## Qué agrega (GRAINBOX 04)

En los pads **Granular**, página Grain (las dos perillas que estaban vacías, abajo a la derecha):

| Perilla | Qué hace |
|---|---|
| **Pitch Rnd** | 0–100 %: cada grano suena con su propia desafinación al azar. Al 100 % llega hasta el paso más alto de la escala (mínimo una octava). Se puede modular: LFO, LFO2, LFO3, ENV, VEL, KEY y **CC** (página MOD del pad). |
| **Pitch Mode** | Free (cualquier desafinación) o la desafinación ajustada al paso más cercano de una escala: Semi, Oct, 5th+Oct, Major, Minor, Pent, Shimmr (solo hacia arriba), 6th+Oct, m7+Oct, M7+Oct, 9th+Oct, 4th+5th, 5th+9th, 2 Oct, 2Oct+5, Maj7, Min7, Add9, 5ths. |

Hechos para no glitchear con varios pads granulares a la vez:
- Un grano suena **como máximo 4x** (dos octavas arriba). GRAINBOX 03 permitía 8x, y un grano a 8x lee 8 veces más
  audio.
- **Guarda de CPU:** si el bloque de audio ya gastó el 70 % de su tiempo, los granos nuevos no se transponen hacia
  arriba (lo caro). Hacia abajo y sin cambio cuestan lo mismo que en stock. Usa el medidor de carga de JOEBOX.
- Las perillas se leen una vez por bloque y por pad, no en cada grano.
- No reserva memoria nueva: su estado (menos de 0x200 bytes) vive en el final libre del bloque del LFO de JOEBOX.
- El cálculo vive en el banco 2 (`BBEXTRA.BIN`). Si falta, los granos suenan como en stock en vez de fallar.

Lo que **no** trae de GRAINBOX 03, a propósito: mi Stretch de Clip (JOEBOX 2 tiene el suyo), LFO 2/3, Insert e Input
en pads Granular (JOEBOX los dejó fuera por CPU), Scan, Lvl Rnd, Grain Size/Density/Window/Scatter/Pan Rnd como
destinos de modulación, PGM Out. Se pueden sumar después, de a uno, si hay espacio.

## Parámetros fijos (para no perder CC ni proyectos)

El proyecto guarda los valores y las rutas de modulación (incluidos los CC) **por nombre**, no por número. Mientras
estos nombres no cambien, un proyecto y sus CC siguen funcionando en cualquier versión futura.

| Parámetro | Nombre guardado | Id interno | Desde |
|---|---|---|---|
| Pitch Rnd | `grainpitchrnd` | 0x192 | GRAINBOX 01 (id 0x1cb hasta 03) |
| Pitch Mode | `grainpitchmode` | 0x193 | GRAINBOX 01 (id 0x1cd hasta 03) |

- **Los nombres no se cambian nunca.**
- El id interno sí puede cambiar si una versión futura de JOEBOX lo ocupa. Ya pasó: JOEBOX 2 le dio 0x1c8–0x1cf a
  TapeScam. `apply.py` y `test_grainbox.py` lo detectan.
- El índice de Pitch Mode se guarda como número. Las escalas nuevas van siempre **al final** de la lista.

## Cómo aplicarlo a una versión nueva de JOEBOX

Hace falta `arm-none-eabi-gcc`, Python 3 con `unicorn capstone numpy`, y el firmware stock 3.1.9 de 1010music.

```sh
git clone https://github.com/j3threejay/blackbox-mod joebox
cp BLACKBOX-3.1.9.bin joebox/firmware/        # el stock, de https://1010music.com/downloads
grainbox/build.sh joebox 05                   # aplica, compila, prueba y crea docs/blackbox-mod-grainbox-05.json
```

`build.sh` hace lo siguiente:
1. `apply.py` revisa que la versión de JOEBOX deje espacio y no use nuestros ids. Si algo choca, se detiene con un
   mensaje.
2. Copia el overlay dentro de la carpeta de JOEBOX. Lo único que edita de JOEBOX son dos líneas: el nombre en pantalla
   (`release.h`) y `gb_dsp` en la lista del banco 2 (`build.sh`).
3. Compila con el `build.sh` de JOEBOX.
4. Aplica los parches de JOEBOX y luego `grainbox`, justo antes de `cave`. Cada parche verifica los bytes que
   reemplaza, así que si JOEBOX movió algo, falla en voz alta.
5. Corre `test_grainbox.py`.
6. Genera el parche de release.

Además conviene correr las pruebas propias de JOEBOX sobre la imagen resultante. `test_lfo.py` va a fallar en un solo
punto esperado: el almacén de 96 que ahora es 128.

### Si algo choca

- **Id ocupado:** elegir otro id libre, cambiarlo en `src/gb.h` y `patches/grainbox.py` (`P_PITCHRND`, `P_PMODE`) y
  agregarlo a la tabla de arriba. No hay que cambiar los nombres.
- **Sin espacio en el banco 1:** la cueva tiene 57 736 bytes y JOEBOX 2 + GRAINBOX 04 usan 57 363. Mover más código a
  `gb_dsp.c` (banco 2), o sacar algo de JOEBOX que no uses.
- **Un sitio de enganche cambió:** `patch.py` dice la dirección. Hay que volver a encontrar la función en la versión
  nueva.

## Archivos

| Archivo | Qué es |
|---|---|
| `src/gb_gran.c` | Banco 1: los enganches (inicio de grano, CC, reset, registro, valores por defecto). |
| `src/gb_dsp.c` | Banco 2: la desafinación por grano, las escalas y el tope de 4x. |
| `src/gb.h` | Ids y el estado compartido. |
| `patches/grainbox.py` | Los parches: dónde se engancha cada cosa. |
| `apply.py`, `build.sh` | Aplican el paquete a un árbol de JOEBOX y lo compilan. |
| `test_grainbox.py` | Pruebas en emulador (registro, escalas, tope, guarda de CPU, CC, reset). |
