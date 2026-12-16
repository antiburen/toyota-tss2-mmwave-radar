# Prueba de campo del 2026-11-06 en trípode (segunda sesión del día)

**Montaje**
- **Lugar:** la misma explanada de la mañana (unos **71 × 36 m**, verja al fondo a ~73 m, árboles a ~109 m) y la misma orientación: ver `../campo_20261106/RESULTADOS.md`.
- **Radar en un trípode**, nivelado al principio. Desde ~12:00:39, inclinado unos **3–5° hacia arriba** (ver prueba 1).
- Emulador de cámara a 0 km/h, salvo en la prueba 8.
- Horas: las de la Raspberry.

## Ficheros

| Fichero | Qué es |
|---|---|
| `campo_20261106_115427.log.gz` | Los dos buses CAN (`candump -L can0 can1`), de 11:54:27 a 12:45 |
| `campo_20261106_115427_pistas.sse.gz` | Pistas de `/datos`, de 11:54:27 a 12:26: **solo las válidas** (VALID = 1 o puntuación > 50) |
| `campo_20261106_122650_pistas.sse.gz` | De 12:26:50 a 12:34: válidas + no válidas que se mueven a 0,8 m/s o más |
| `campo_20261106_123433_pistas.sse.gz` | De 12:34:33 a 12:45: **todas**, con el campo `"ok"` (false = no válida) |

Los scripts están en `../campo_20261106/`: `linea_tiempo.py`, `ventana.py`, `cercanas.py`, `tramos.py`, `vigilar_cerca.py`, `tapado.py`, `actividad.py`, `flags_c.py` y `pistas_crudas.py` (pistas A del candump **incluidas las no válidas**; necesita `cantools` y `radar_tss2.dbc`; argumentos: log, desde, hasta y, opcionales, distancia máxima, DBC y velocidad mínima).

## Cronología

| Hora | Prueba |
|---|---|
| 11:54:27–11:57:18 | 0: nivelado, sin nadie delante |
| 11:57:19–11:58:48 | 1: giros de pocos grados a cada lado y luego vaivén |
| desde ~12:00:39 | Radar inclinado 3–5° hacia arriba |
| 12:03:41–12:05:14 | 2: alejarse por el eje hasta la verja y volver |
| 12:05:29–12:10:05 | 3: apertura, quieto en varios puntos |
| 12:16:39–12:17:01 | 4: radar tapado con la mano unos segundos (el tapado largo de 2 minutos no se llegó a hacer) |
| 12:17–12:23 | 5: andando por líneas paralelas al eje |
| 12:24:22–12:24:45 | 6: un coche da la vuelta por dentro del recinto |
| 12:30:28–12:32:08 | 7: velocidad emulada 0, 5, 10, 30 y 0 km/h, con una persona quieta a un lado |

## Resultados

**0. Fantasmas con el radar nivelado.** Tres ecos quietos con puntuación 100: a **7,2 m** (0,9 m a la derecha), **9,6 m** (0,6 m a la izquierda) y **12,6 m** (0,4 m a la derecha).

**1. Los fantasmas son rebotes del suelo.**
- **Girando el radar** (11:57:19–11:58:48), el de ~9,5 m cambió de ángulo como un objeto fijo del suelo: +3° → −1,5° → +6°. Los otros dos aparecían y desaparecían.
- **Inclinándolo 3–5° hacia arriba** (desde ~12:00:39) desaparecieron todos los fantasmas cercanos, y la verja se seguía viendo.
- **Conclusión:** son rebotes del suelo donde el borde inferior del haz lo toca, en la franja de 7 a 13 m. **Recomendación: montar el radar un poco inclinado hacia arriba.**

**2. Persona alejándose por el eje** (12:03:41–12:05:14): seguida desde 1,5 m hasta **71 m** (la verja), con puntuación 100 hasta ~38 m y 60–76 después, y un corte breve hacia 57 m. A la vuelta reaparece a 55 m. Algo más débil que por la mañana (100 hasta 50 m), probablemente por la inclinación hacia arriba.

**3. Apertura con la persona quieta** (12:05:29–12:10:05): la pantalla de entonces solo la enseñaba en el centro (11,8–13,5 m, a 1 m o menos del eje, ±5°); a 2 m o más del eje, nada. La distancia real era 11,8–13,5 m (a ojo parecían 15 m). La prueba 5 explica por qué: fuera de su carril el radar la marca como no válida.

**4. Tapado con la mano unos segundos (12:16:39–12:17:01, 21 s).** Desaparecen todas las pistas, las pistas C pasan a 127 (vacía), el estado sigue «OK», ningún mensaje cambia de ritmo y 0x1A2, 0x1A3 y 0x3D0–0x3D3 siguen en reposo. Igual que por la mañana. El tapado largo (2 minutos, para ver si salta un aviso de bloqueo) **no se llegó a hacer**: queda pendiente.

**5. Andando por líneas paralelas al eje** (12:16–12:23): el radar le siguió en todas, a ~3,5, ~10 y ~14,5 m a la derecha y a ~5,5, ~10,5 y ~16,5 m a la izquierda, desde unos **±45°** (9,8 m a −42°, 9,3 m a +47°) hasta más de 40 m. **Siempre como VALID = 0 y puntuación 0**, así que la pantalla (criterio de openpilot: VALID = 1 o puntuación > 50) no las enseñaba.

**6. Un coche dando la vuelta por dentro del recinto** (12:24:22–12:24:45), también como VALID = 0:
- Ida por la derecha alejándose: de 22 a 57 m, de −32° a −11°, a +4,4…+5,2 m/s (≈ 18 km/h).
- Giro al fondo a ~60 m en el centro: lo único que enseñaba la pantalla.
- Vuelta por la izquierda: de 50 a 16 m, de +13° a +40°, a −5 m/s.

**7. Velocidad emulada** (12:30:28–12:32:08; 0, 5, 10, 30 y 0 km/h) con la persona quieta a 12,2 m y 4,4 m a la derecha (−20°): seguida todo el rato como VALID = 0 con v ≈ 0 a todas las velocidades: **la velocidad no la hace válida**. A 30 km/h desaparecieron casi todos los demás ecos quietos de los lados y la persona siguió.

**8. Reanálisis de la mañana** (con `pistas_crudas.py` sobre el candump): al cruzar de lado a ~11 m (10:47:58–10:48:11) el radar la siguió **todo el cruce**, de +39° a −45° (lateral de +10,4 a −10,2 m, ~1,6 m/s), como VALID = 0 con velocidad radial de −1,1 a +0,4 m/s. Solo los 3 s centrales fueron VALID = 1, y la pantalla solo enseñaba esos.

**Ecos quietos no válidos típicos** (delante; lateral, + = izquierda): (16,4; −12,3), (12,5; −7,2), (9,6; −8,8), (8,7; +8,3), y un matorral a (32; +23) que se mueve a 0,5–0,8 m/s con el viento. Su posición baila entre 0,05 y 0,8 m (más cuanto más lejos y más a un lado).

**FLAGS_C (byte 4 de las pistas C)**, con `flags_c.py` (empareja cada pista C con el objeto por distancia **y** ángulo):
- Persona andando o quieta: **0/0/0 en el 95–100 %** de las tramas.
- Verja de 73 m: bits 6–7 = 1 o 2 en el 65 %.
- Coche: ninguna pista C emparejada.
- Esto **desmiente la hipótesis de la mañana** (bits 6–7 = persona): por la mañana se emparejó solo por distancia y seguramente se cogió otro eco. FLAGS_C sigue sin descifrar; parece más relacionado con objetos quietos que reflejan mucho.

**Mensajes sin descifrar** (`actividad.py`):
- **0x3D0–0x3D3 se activaron solo durante los giros** (11:57:20–11:59:00), y en ningún otro momento de las dos sesiones. 0x3D0 y 0x3D1 mientras el fantasma de 9,5 m estaba en −1,5°, y 0x3D2 y 0x3D3 mientras estaba en +5°, es decir, uno de cada lado. **¿Detección de que el eje del radar se ha movido?** Pendiente de confirmar con giros medidos.
- **0x1A1, byte 2** (la probable autocalibración del eje): 20 con el radar nivelado; entre 14 y 27 durante los giros; **72 al inclinarlo hacia arriba** (12:01), y luego sube despacio hasta 89 a las 12:45. Cuadra con un ángulo de calibración que el radar va aprendiendo.
- 0x1A2 y 0x1A3, en reposo toda la sesión.

## Conclusiones

- **El radar informa de todo lo que ve en unos ±45°**, pero solo marca como válido lo que está **en su carril** (±1,5 m del eje). Lo que se mueve lo sigue en toda la apertura; lo quieto fuera del carril también sale, pero mezclado con matorrales y rebotes.
- **La velocidad que da es solo la radial** (Doppler): alguien que cruza de lado justo delante da v ≈ 0 aunque ande a 1,6 m/s.
- Los fantasmas cercanos son el suelo y se quitan inclinando el radar un poco hacia arriba.

## Cambios en la pantalla

Hechos durante la sesión y desplegados en la Pi a las 12:26 y a las 12:34. Copia de los anteriores en la Pi: `registros/.comun.py.antes_20261106`, `.pantalla.py.antes_20261106` y `.pantalla.html.antes_20261106`.
- `comun.DecodificadorRadar.pistas(..., moviles_no_validas=)` añade las no válidas con `"op": False`.
- `pantalla.py` las manda todas (`MIN_V_NO_VALIDA = 0.0`) con `"ok"`.
- `pantalla.html`: selector «Fuera de su carril» y las no válidas como círculo hueco (○ en la tabla).

Hechos después, en el PC (**sin desplegar**: la Pi estaba apagada; hay que copiar `pantalla.html` la próxima vez):
- **Velocidad real** calculada por cómo se desplaza cada pista (regresión lineal de x(t) e y(t) sobre sus últimos 3 s), columna «v. real» en la tabla, y el filtro «Fuera de su carril» usa la mayor de la radial y la real.
- **Colores** según el movimiento real, con uno nuevo, **violeta = cruza**, y una **rayita** hacia donde se mueve.
- Fuera el brillo de las pistas al pasar el barrido (es decorativo), y una leyenda en la página.
- Comprobado reproduciendo las grabaciones en el PC: con 1,5 s de ventana los ecos quietos parecían moverse (el 25 % de las muestras a 0,5 m/s o más); con 3 s y exigiendo un movimiento uniforme, menos del 1 %. Con «> 0,8 m/s» en la grabación de las 12:34 se ve de media 0,04 no válidas quietas (0,46 con la ventana de 1,5 s): algún parpadeo de menos de 1 s de la vegetación de los lados, cuya pista resbala 2–3 m. La persona que cruzaba por la mañana sale a 1,5–1,8 m/s durante todo el cruce.

## Para la próxima sesión

- **Velocidad real:** confirmarla con alguien cruzando de lado a varias distancias (debe salir violeta).
- **Tapado largo** (no se hizo): 2 minutos con la mano, con un trapo y con una chapa.
- **Distancia** con marcas medidas con un metro.
- **Giros medidos** (p. ej. 2°, 5° y 10° a cada lado) para ver 0x3D0–0x3D3 y 0x1A1.
- **Filtro de fondo** en la pantalla (tarea propuesta aparte).
- **¿Da la RCS (tamaño radar)?** Ningún campo conocido es la RCS. En el mismo sitio (~20 m), 30 s cada uno: un reflector de esquina (tres chapas formando la esquina de un cubo), una persona quieta y algo pequeño (una lata). Ver si FLAGS_C (bits 6–7), la puntuación u otro campo sube y baja en ese orden.
