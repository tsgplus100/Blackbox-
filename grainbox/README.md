# GRAINBOX sobre JOEBOX: el paquete de la mod

Esta carpeta contiene GRAINBOX como un **agregado** sobre JOEBOX, no como una copia modificada. Cuando salga una
versión nueva de JOEBOX, se aplica este mismo paquete encima y se compila. No hay que portar nada a mano mientras
JOEBOX no cambie las partes del firmware donde GRAINBOX se engancha. Si las cambia, el script lo detecta y avisa
antes de compilar.

Desde GRAINBOX 04 la base es **JOEBOX 2**. GRAINBOX 01–03 (sobre JOEBOX 1) siguen en `src/` y `patches/` de la raíz
del repo, sin cambios.

## Qué agrega (GRAINBOX 07)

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

### Macros (GRAINBOX 06)

Cuatro perillas **Macro 1–4** (0–100 %) en el menú **FX → DLY → pestaña OUT**, después de Level, Low Cut y Output.
Para usarlas, en la página MOD de cualquier pad elige **MAC1–MAC4** como Source y el parámetro que quieras como
destino, con su Amount (puede ser negativo). Una macro puede mover cualquier cantidad de parámetros en cualquier
cantidad de pads a la vez: por ejemplo, MAC1 abre el filtro de 3 pads, sube el envío a reverb de otro y baja Freeze
del granular, todo con una perilla.

- Se guardan con el proyecto (`macro1`–`macro4`), y las rutas MAC1–MAC4 de cada pad también (stock las guarda como
  `mod5`–`mod8`).
- Al girar una macro, su valor llega en ~20 ms, sin saltos.
- Internamente son 4 de las 10 fuentes de modulación globales que el motor trae y el Blackbox nunca alimenta (las
  entradas CV del modelo Eurorack). JOEBOX ya usa 4 para EXP1/EXP2/PUMP/LINR; las macros son las siguientes 4. Quedan
  2 libres.
- Costo de CPU: 4 lecturas de ajustes por bloque de audio, nada más.

GRAINBOX 04 traía Pitch Rnd y Pitch Mode; en 05 se sacaron (no se usaban).

### Qué se sacó de JOEBOX (GRAINBOX 07)

**Smash** (modelo del compresor master) y **Room** (tipo de la reverb) se sacaron "por ahora", para liberar espacio de
código: el banco 1 pasó de 37 a 901 bytes libres, y `BBEXTRA.BIN` quedó ~3,8 KB más chico.

- El compresor queda Off, Stock, Glue, Punch, Opto, Squash, Limit. La reverb queda solo Plate.
- Un proyecto o ajuste guardado con Smash vuelve a Stock, y uno con Room vuelve a Plate, en pantalla también.
- Ojo: no consumían CPU salvo que estuvieran elegidos, así que sacarlos no cambia la estabilidad; solo libera espacio.
- Para recuperarlos: en `apply.py`, `DROP_SMASH_ROOM = False`, y recompilar desde un JOEBOX limpio.
- Son ediciones de una línea en `comp.c`, `fx2.c`, `master.c` y `build.sh` de JOEBOX, más borrar `smash.c` y
  `fx2_room.c`. Cada una se verifica: si JOEBOX cambia ese texto, `apply.py` se detiene.

Lo que **no** trae de GRAINBOX 03, a propósito: mi Stretch de Clip (JOEBOX 2 tiene el suyo), LFO 2/3, Insert e Input
en pads Granular (JOEBOX los dejó fuera por CPU), Scan, Lvl Rnd, las escalas, PGM Out.

## Parámetros fijos (para no perder CC ni proyectos)

El proyecto guarda los valores y las rutas de modulación (incluidos los CC) **por nombre**, no por número. Mientras
estos nombres no cambien, un proyecto y sus CC siguen funcionando en cualquier versión futura.

| Parámetro | Nombre guardado | Id interno | Desde |
|---|---|---|---|
| Freeze | `grainfreeze` | 0x192 | GRAINBOX 05 |
| Macro 1 | `macro1` | 0x193 | GRAINBOX 06 |
| Macro 2 | `macro2` | 0x195 | GRAINBOX 06 |
| Macro 3 | `macro3` | 0x196 | GRAINBOX 06 |
| Macro 4 | `macro4` | 0x13d | GRAINBOX 06 |
| Fuentes MAC1–MAC4 | `mod5`–`mod8` (nombres de stock) | códigos 0x13–0x16 | GRAINBOX 06 |

- **Los nombres no se cambian nunca.**
- El id interno sí puede cambiar si una versión futura de JOEBOX lo ocupa. Ya pasó: JOEBOX 2 le dio 0x1c8–0x1cf a
  TapeScam. `apply.py` y `test_grainbox.py` lo detectan.

## Cómo aplicarlo a una versión nueva de JOEBOX

Hace falta `arm-none-eabi-gcc`, Python 3 con `unicorn capstone numpy`, y el firmware stock 3.1.9 de 1010music.

```sh
git clone https://github.com/j3threejay/blackbox-mod joebox
cp BLACKBOX-3.1.9.bin joebox/firmware/        # el stock, de https://1010music.com/downloads
grainbox/build.sh joebox 08                   # aplica, compila, prueba y crea docs/blackbox-mod-grainbox-08.json
```

`build.sh` hace lo siguiente:
1. `apply.py` revisa que la versión de JOEBOX deje espacio y no use nuestros ids. Si algo choca, se detiene con un
   mensaje.
2. Copia el overlay dentro de la carpeta de JOEBOX. Edita de JOEBOX el nombre en pantalla
   (`release.h`), `gb_dsp` en la lista del banco 2 (`build.sh`) y, en 07, las líneas que sacan Smash y Room.
3. Compila con el `build.sh` de JOEBOX.
4. Aplica los parches de JOEBOX y luego `grainbox`, justo antes de `cave`. Cada parche verifica los bytes que
   reemplaza, así que si JOEBOX movió algo, falla en voz alta.
5. Corre `test_grainbox.py`.
6. Genera el parche de release.

Además conviene correr las pruebas propias de JOEBOX sobre la imagen resultante. `test_lfo.py` va a fallar en dos
puntos esperados: el almacén de 96 que ahora es 128, y la página Grain con Freeze.

### Si algo choca

- **Id ocupado:** elegir otro id libre, cambiarlo en `src/gb.h` (`P_FREEZE`, `P_MACRO1`–`4`) y en `patches/grainbox.py` / `test_grainbox.py` si aparece ahí, y
  agregarlo a la tabla de arriba. No hay que cambiar los nombres.
- **Sin espacio en el banco 1:** la cueva tiene 57 736 bytes y JOEBOX 2 + GRAINBOX 07 usan 56 835 (quedan 901 bytes, gracias a sacar Smash y Room). Mover más código a
  `gb_dsp.c` (banco 2), o sacar algo de JOEBOX que no uses.
- **Un sitio de enganche cambió:** `patch.py` dice la dirección. Hay que volver a encontrar la función en la versión
  nueva.

## Archivos

| Archivo | Qué es |
|---|---|
| `src/gb_gran.c` | Banco 1: los enganches (bloque del pad, CC, reset, registro, valores por defecto). |
| `src/gb_dsp.c` | Banco 2: Freeze, el cabezal de cada voz frenado tras el bloque. |
| `src/gb_macro.c` | Banco 1: las macros (tick del motor, página OUT del delay, valores por defecto, lista de fuentes). |
| `src/gb.h` | Ids y el estado compartido. |
| `patches/grainbox.py` | Los parches: dónde se engancha cada cosa. |
| `apply.py`, `build.sh` | Aplican el paquete a un árbol de JOEBOX y lo compilan. |
| `test_grainbox.py` | Pruebas en emulador (registro, página, Freeze 0/50/100 %, saltos, LFO, CC, reset, macros, sin Smash / Room). |
