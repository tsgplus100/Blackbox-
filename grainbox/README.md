# GRAINBOX sobre JOEBOX: el paquete de la mod

Esta carpeta contiene GRAINBOX como un **agregado** sobre JOEBOX, no como una copia modificada. Cuando salga una
versión nueva de JOEBOX, se aplica este mismo paquete encima y se compila. No hay que portar nada a mano mientras
JOEBOX no cambie las partes del firmware donde GRAINBOX se engancha. Si las cambia, el script lo detecta y avisa
antes de compilar.

Desde GRAINBOX 04 la base es **JOEBOX 2**. GRAINBOX 01–03 (sobre JOEBOX 1) siguen en `src/` y `patches/` de la raíz
del repo, sin cambios.

## Qué agrega (GRAINBOX 14)

En los pads **Granular**, página Grain (las perillas 7 y 8, que estaban vacías):

| Perilla | Qué hace |
|---|---|
| **Freeze** | 0–100 %: cuánto se frena el cabezal de lectura. 100 % = congelado: como poner Speed en 0 pero sin tocar Speed, los granos siguen saliendo del mismo punto. 50 % = a media velocidad. 0 % = normal. Se puede modular: LFO, LFO2, LFO3, ENV, VEL, KEY y **CC** (página MOD del pad), para congelar y soltar en vivo con un controlador. |
| **Scan** (GRAINBOX 08) | 0–100 % del sample: corre el punto donde lee cada grano, dando la vuelta al sample. Con Freeze al 100 % el cabezal queda quieto y Scan decide dónde leen los granos; con un LFO en Scan, los granos recorren el sample. |

**Modulación de los parámetros de grano (GRAINBOX 08):** Grain Size, Density, Window, Pan Rnd, Freeze y Scan tienen
página MOD. Fuentes: VEL, KEY, LFO, LFO2, LFO3, ENV, **CC**, EXP1–LINR y MAC1–MAC4. Amount 100 % = todo el recorrido
de la perilla, y también puede ser negativo.
- Size, Window, Pan Rnd y Scan se aplican a cada grano al nacer; cada grano conserva lo que tenía al empezar.
- Density se aplica una vez por bloque de audio por pad, igual que si giraras la perilla.
- Si un pad no tiene nada ruteado y Scan está en 0, cada grano cuesta lo mismo que en stock más una revisión de su lista
  de rutas. El cálculo vive en el banco 2.
- Las rutas por CC / EXP / MAC de todos los pads comparten una lista de 32 (stock no tiene dónde guardarlas para estos
  parámetros). Si se llenara, las siguientes rutas por CC no harían efecto; las de VEL/KEY/LFO/ENV no tienen límite
  propio (son las 8 del pad).

Pensado para no cargar la CPU:
- Lee la perilla una vez por bloque de audio y por pad, no en cada grano.
- Solo devuelve el cabezal de cada voz a donde corresponde después del bloque del pad: no agrega trabajo por grano.
- Un cabezal que saltó (loop, nota nueva en la voz) se deja donde cayó.
- No reserva memoria nueva: su estado vive en el final libre del bloque del LFO de JOEBOX.
- El cálculo vive en el banco 2 (`BBEXTRA.BIN`). Si falta, los pads Granular suenan como en stock en vez de fallar.

### Macros (GRAINBOX 06, en el Mixer desde 08)

**En el Mixer (GRAINBOX 08; desde 14 solo en Mute / Solo):** al apretar MIX una segunda vez (pantalla Mute, y
Solo), los 4 faders de los costados son Macro 1–4. En la vista Mix simple las perillas vuelven a ser las de fábrica
(Level, Pan y moverse por los pads) y los faders de macro no se dibujan. En Mute / Solo, los 4 faders son Macro 1–4 (el cuadro de abajo de cada fader muestra su valor en %; desde 12 GRAINBOX los dibuja él mismo sin colgarlos de la pantalla, porque una unidad vieja se reiniciaba al tocar un pad con 09 y 10: se controlan con las perillas, no se arrastran con el dedo),
y cada perilla física mueve el fader que tiene al lado:

| Perilla | Fader | Macro |
|---|---|---|
| arriba izquierda | izquierda arriba | Macro 1 |
| abajo izquierda | izquierda abajo | Macro 2 |
| arriba derecha | derecha arriba | Macro 3 |
| abajo derecha | derecha abajo | Macro 4 |

- Cada clic de perilla mueve un 2 %. También se pueden arrastrar con el dedo.
- Funciona igual en las pantallas Mute y Solo (MIX), así que puedes mutear pads y mover macros a la vez.
- A cambio, en el Mixer ya no están el Level y el Pan del pad seleccionado (los dos faders de la derecha) ni sus
  perillas. Se siguen ajustando en la página del pad.
- Stock construye estos 4 faders pero nunca los pone en pantalla (en 08 por eso no se veían); desde 09 se agregan. Si un fader queda raro o una
  perilla mueve la macro equivocada, avísame.

Las mismas cuatro macros siguen también en **FX → DLY → pestaña OUT**, después de Level, Low Cut y Output.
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
| Scan | `grainscan` | 0x18a | GRAINBOX 08 |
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
   (`release.h`), `gb_dsp` en la lista del banco 2 (`build.sh`), en 07 las líneas que sacan Smash y Room y, en 13,
   el filtro de respaldo de JOEBOX (`filter.c`, ver abajo).
3. Compila con el `build.sh` de JOEBOX.
4. Aplica los parches de JOEBOX y luego `grainbox`, justo antes de `cave`. Cada parche verifica los bytes que
   reemplaza, así que si JOEBOX movió algo, falla en voz alta.
5. Corre `test_grainbox.py`.
6. Genera el parche de release.

Además conviene correr las pruebas propias de JOEBOX sobre la imagen resultante. Fallan solo puntos esperados: `test_lfo.py` (almacén de
96 → 128, página Grain con Freeze y Scan), `test_duck.py` (lista de fuentes de 20), `test_meter.py` (el slot del Mixer
ahora es nuestro y llama al de JOEBOX) y, por sacar Smash y Room, `test_comp`, `test_fx2`, `test_master`, `test_prism`
y `test_smash`.

### El filtro sin banco 2 (corregido en 13)

Si el banco 2 no está activo (no hay `BBEXTRA.BIN`, o JOEBOX no pudo escribirlo tras dos intentos: en TOOLS aparece
`!` delante de las cifras de carga), JOEBOX usa el filtro por voz original de 1010music. Ese filtro lee dos punteros
en el objeto de filtro +0x60 / +0x64, justo donde JOEBOX guarda la velocidad de la voz, así que la primera nota se
caía (error de bus en 0x0807636a). Una unidad vieja se reiniciaba así con cualquier pad desde GRAINBOX 08.
`apply.py` (`FILTER_FALLBACK`) devuelve esos dos punteros (objeto + 4 y + 0x18, los del constructor) solo durante la
llamada y después restaura los valores de JOEBOX. Sin banco 2 siguen apagados Prism, Confetti, los inserts, los
modos de máquina y lo granular de GRAINBOX (Freeze, Scan, modulación de grano).

### Si algo choca

- **Id ocupado:** elegir otro id libre, cambiarlo en `src/gb.h` (`P_FREEZE`, `P_SCAN`, `P_MACRO1`–`4`) y en `patches/grainbox.py` / `test_grainbox.py` si aparece ahí, y
  agregarlo a la tabla de arriba. No hay que cambiar los nombres.
- **Sin espacio en el banco 1:** la cueva tiene 57 736 bytes y JOEBOX 2 + GRAINBOX 14 usan 57 715 (quedan 21 bytes; lo próximo tiene que ir al banco 2 o reemplazar algo). Mover más código a
  `gb_dsp.c` (banco 2), o sacar algo de JOEBOX que no uses.
- **Un sitio de enganche cambió:** `patch.py` dice la dirección. Hay que volver a encontrar la función en la versión
  nueva.

## Archivos

| Archivo | Qué es |
|---|---|
| `src/gb_gran.c` | Banco 1: los enganches (bloque del pad, CC, reset, registro, valores por defecto). |
| `src/gb_dsp.c` | Banco 2: Freeze, Scan y la modulación de Size, Density, Window y Pan Rnd. |
| `src/gb_macro.c` | Banco 1: las macros (tick del motor, faders y perillas del Mixer, página OUT del delay, valores por defecto, lista de fuentes). |
| `src/gb.h` | Ids y el estado compartido. |
| `patches/grainbox.py` | Los parches: dónde se engancha cada cosa. |
| `apply.py`, `build.sh` | Aplican el paquete a un árbol de JOEBOX y lo compilan. |
| `test_grainbox.py` | Pruebas en emulador (registro, página, Freeze 0/50/100 %, saltos, LFO, CC, reset, macros, Mixer, Scan, modulación de grano, sin Smash / Room). |
