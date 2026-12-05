# GRAINBOX sobre JOEBOX: el paquete de la mod

Esta carpeta contiene GRAINBOX como un **agregado** sobre JOEBOX, no como una copia modificada. Cuando salga una
versión nueva de JOEBOX, se aplica este mismo paquete encima y se compila. No hay que portar nada a mano mientras
JOEBOX no cambie las partes del firmware donde GRAINBOX se engancha. Si las cambia, el script lo detecta y avisa
antes de compilar.

Desde GRAINBOX 04 la base es **JOEBOX 2**. GRAINBOX 01–03 (sobre JOEBOX 1) siguen en `src/` y `patches/` de la raíz
del repo, sin cambios.

## Qué agrega (GRAINBOX 05)

En los pads **Granular**, página Grain (la séptima perilla, la que estaba vacía):

| Perilla | Qué hace |
|---|---|
| **Freeze** | 0–100 %: cuánto se frena el cabezal de lectura. 100 % = congelado: como poner Speed en 0 pero sin tocar Speed, los granos siguen saliendo del mismo punto. 50 % = a media velocidad. 0 % = normal. Se puede modular: LFO, LFO2, LFO3, ENV, VEL, KEY y **CC** (página MOD del pad), para congelar y soltar en vivo con un controlador. |

Pensado para no cargar la CPU:
- Lee la perilla una vez por bloque de audio y por pad, no en cada grano.
- Solo devuelve el cabezal de cada voz a donde corresponde después del bloque del pad: no agrega trabajo por grano.
- Un cabezal que saltó (loop, nota nueva en la voz) se deja donde cayó.
- No reserva memoria nueva: su estado vive en el final libre del bloque del LFO de JOEBOX.
- El cálculo vive en el banco 2 (`BBEXTRA.BIN`). Si falta, los pads Granular suenan como en stock en vez de fallar.

GRAINBOX 04 traía Pitch Rnd y Pitch Mode; en 05 se sacaron (no se usaban).

Lo que **no** trae de GRAINBOX 03, a propósito: mi Stretch de Clip (JOEBOX 2 tiene el suyo), LFO 2/3, Insert e Input
en pads Granular (JOEBOX los dejó fuera por CPU), Scan, Lvl Rnd, las escalas, PGM Out.

## Parámetros fijos (para no perder CC ni proyectos)

El proyecto guarda los valores y las rutas de modulación (incluidos los CC) **por nombre**, no por número. Mientras
estos nombres no cambien, un proyecto y sus CC siguen funcionando en cualquier versión futura.

| Parámetro | Nombre guardado | Id interno | Desde |
|---|---|---|---|
| Freeze | `grainfreeze` | 0x192 | GRAINBOX 05 |

- **Los nombres no se cambian nunca.**
- El id interno sí puede cambiar si una versión futura de JOEBOX lo ocupa. Ya pasó: JOEBOX 2 le dio 0x1c8–0x1cf a
  TapeScam. `apply.py` y `test_grainbox.py` lo detectan.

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

Además conviene correr las pruebas propias de JOEBOX sobre la imagen resultante. `test_lfo.py` va a fallar en dos
puntos esperados: el almacén de 96 que ahora es 128, y la página Grain con Freeze.

### Si algo choca

- **Id ocupado:** elegir otro id libre, cambiarlo en `src/gb.h` y `patches/grainbox.py` (`P_FREEZE`) y
  agregarlo a la tabla de arriba. No hay que cambiar los nombres.
- **Sin espacio en el banco 1:** la cueva tiene 57 736 bytes y JOEBOX 2 + GRAINBOX 05 usan 57 035. Mover más código a
  `gb_dsp.c` (banco 2), o sacar algo de JOEBOX que no uses.
- **Un sitio de enganche cambió:** `patch.py` dice la dirección. Hay que volver a encontrar la función en la versión
  nueva.

## Archivos

| Archivo | Qué es |
|---|---|
| `src/gb_gran.c` | Banco 1: los enganches (bloque del pad, CC, reset, registro, valores por defecto). |
| `src/gb_dsp.c` | Banco 2: Freeze, el cabezal de cada voz frenado tras el bloque. |
| `src/gb.h` | Ids y el estado compartido. |
| `patches/grainbox.py` | Los parches: dónde se engancha cada cosa. |
| `apply.py`, `build.sh` | Aplican el paquete a un árbol de JOEBOX y lo compilan. |
| `test_grainbox.py` | Pruebas en emulador (registro, página, Freeze 0/50/100 %, saltos, LFO, CC, reset). |
