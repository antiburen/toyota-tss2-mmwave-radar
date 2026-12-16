# Prueba de campo del 2026-11-06 (primera en espacio abierto)

**Montaje**
- **Lugar:** explanada de tierra llana de unos **71 × 36 m** (medido en Google Earth: 2 520 m², 213 m de perímetro). El radar estaba en el centro del lado norte, junto a los árboles, mirando hacia el sur a lo largo del lado largo. Detrás del radar había árboles y coches aparcados. Al fondo, a unos 71 m, termina la explanada y empieza la vegetación. A los lados quedan unos 18 m hasta el borde: a la derecha del radar, una carretera; a la izquierda, matorral.
- Radar casi a ras de suelo, en un soporte poco estable y sin nivelar.
- Radar alimentado con dos baterías de plomo de 6 V 9 Ah en serie (12,9 V).
- Raspberry alimentada con una batería portátil de 10 000 mAh. Tuvo bajadas de tensión (`get_throttled` 0x50000), pero funcionó toda la sesión.
- Red: hotspot del móvil.
- Emulador de cámara a 0 km/h.
- Una sola persona, que hizo las pruebas y miraba la pantalla.

**Estado del radar:** «OK» toda la sesión. Sin averías activas: U010487 confirmado de antes, C1A1100 y U030557 históricos (`diagnostico_20261106_104054.txt`).

## Ficheros

| Fichero | Qué es |
|---|---|
| `campo_20261106_104051.log.gz` | Los dos buses CAN, de 10:40:51 a 10:56 (`candump -L can0 can1`; se lee con `zcat` + `canplayer` o con los scripts) |
| `campo_20261106_104152_pistas.sse.gz` | Las pistas ya decodificadas, tal como las manda `pantalla.py` en `/datos` (líneas `data: {json}`, 20 por segundo) |
| `linea_tiempo.py` | Línea de tiempo por segundos de las pistas que no son fondo (en la Pi: `python3 linea_tiempo.py fichero.sse 10:45:37`) |
| `ventana.py` | Todas las pistas de una ventana de tiempo, quitando los fantasmas fijos |
| `tapado.py` | Compara byte a byte los mensajes del radar antes, durante y después de taparlo |
| `actividad.py` | Actividad de 0x1A2, 0x1A3, 0x3D0–0x3D3 y FLAGS_C cada 10 s (`python -I actividad.py campo_….log.gz`) |
| `foto_pistas.py` | Resumen de 10 s de pistas (presencia, posición, dispersión y puntuación) |

## Cronología (hora de la Raspberry)

| Hora | Prueba |
|---|---|
| 10:45:37–10:45:53 | 0: sin nadie delante |
| 10:45:54–10:47:27 | 1: alejarse andando hasta unos 70 m y volver |
| 10:47:28–10:49:08 | 2: cruzar de lado a lado, a unos 11 m y a unos 27 m |
| 10:49:14–10:49:52 | 3: quieto «a 10 m a ojo» |
| 10:50:04–10:50:20 | 4: radar tapado con la mano |

## Resultados

**0. Fantasmas.** Todos son objetos quietos (velocidad 0, posición fija con 1–5 cm de dispersión):
- **Cercanos**, entre 5 y 17 m y a menos de 1,6 m del eje: (4,6–5,2; ±0,5), (8,0; +1,3), (11,3; +0,8), (12,2; −0,9), (14,2; +1,2) y (17,3; +1,5), en metros (delante; lateral, + = izquierda). El de 17,3 m llega a puntuación 100. Con el radar a ras de suelo y sin nada delante, se interpretan como **rebotes del suelo** (pendiente de confirmar con el radar elevado).
- **Lejanos**: a **73 m** (varias pistas entre −3 y +6 m de lateral, puntuación 0–80) y a **109 m**. **Son reales:** los 73 m son la **verja** del final de la explanada, donde empieza la vegetación (unos 71 m en el mapa, lo que cuadra con la precisión de la medida en el mapa). Los 109 m serán árboles más allá.

**1. Persona alejándose: alcance de unos 68 m.**
- **Ida:** seguida sin cortes desde 2 m hasta **68,5 m**, con puntuación 100 hasta 50 m y 80–96 después. Se pierde al llegar al final de la explanada, donde el radar ya tiene la vegetación de los 73 m. Así que el alcance real con una persona es **al menos 68 m**: el sitio no daba para más.
- **Vuelta:** reaparece a **54,5 m**.
- **Coherencia:** velocidad medida por el radar 1,4–1,7 m/s; desplazamiento 58 m en 38 s, es decir 1,53 m/s. La distancia y la velocidad cuadran entre sí.
- **Lateral:** 0–0,7 m a la derecha, estable (se andaba en línea recta).

**2. Persona cruzando de lado: casi no la detecta.**
- **A unos 11 m:** solo 3 s (10:48:04–10:48:07), mientras pasaba de 1,4 m a la izquierda a 3,2 m a la derecha (unos −16°).
- **A unos 27 m:** solo 2 s (10:48:37–10:48:38), pasando de 0,9 m a la derecha a 1,4 m a la izquierda.
- **Interpretación:** al cruzar, la velocidad radial es casi nula y el radar apenas confirma la pista.
- **Consecuencia:** esta prueba **no sirve para medir la apertura**. Hay que hacerla con la persona quieta en varios puntos.

> **Corrección (reanálisis del candump en la sesión del trípode):** el radar **sí la siguió todo el cruce** a ~11 m, de +39° a −45° (~1,6 m/s), pero como no válida (VALID = 0) porque estaba fuera de su carril; la pantalla solo enseñaba las válidas. Solo los 3 s centrales fueron válidos.

**3. Persona quieta: seguida sin cortes 34 s**, con puntuación 100, a **14,1 m** y 0,6 m a la derecha, velocidad 0,0. A ojo parecía estar «a 10 m a ojo». Por la coherencia de la prueba 1, la medida buena es la del radar.

**4. Tapado con la mano 15 s.**
- **Pistas:** desaparecen todas al instante, también los fantasmas. Vuelven en cuanto se destapa.
- **Pistas C (0x1B4–0x1BB):** el byte 1 pasa a 127, que significa pista vacía.
- **Sin aviso de bloqueo:** no cambia el ritmo de ningún mensaje, el estado sigue «OK», y 0x1A2, 0x1A3 y 0x3D0–0x3D3 siguen en reposo.

**Mensajes sin descifrar.**
- **0x1A2, 0x1A3 y 0x3D0–0x3D3** estuvieron **en reposo toda la sesión**: `00 FE ×3`, `01 FC 00 01 FC 00` y `80 ×6` (byte 0 = contador). No reaccionan a una persona andando ni quieta, ni a tapar el radar 15 s.
- **FLAGS_C (byte 4 de las pistas C)**: lo que se vio en esta sesión fue esto (la hipótesis de abajo **no se sostiene**, ver la corrección):

| Objeto | FLAGS_C más frecuentes (bits 0–2 / 3–5 / 6–7) |
|---|---|
| Persona quieta a 14 m | 2/6/1, 2/3/1, 2/7/1, 2/4/1, 2/0/2 (y 0/0/0) |
| Fantasma a 11,3 m | 4/6/0, 4/7/0, 3/6/0, 3/7/0 |
| Objeto a 73 m | x/0/0 (x de 0 a 5) |

Hipótesis de entonces: ¿bits 6–7 = tipo de objeto («persona») o «se ha movido alguna vez»?

> **Corrección (sesión del trípode, el mismo día a mediodía; ver `../campo_20261106_tripode/RESULTADOS.md`):** la hipótesis «bits 6–7 de FLAGS_C = persona» **no se sostiene**. Emparejando cada pista C con el objeto por distancia **y** ángulo (`flags_c.py`): persona andando o quieta → FLAGS_C 0/0/0 en el 95–100 % de las tramas; la verja de 73 m → bits 6–7 = 1 o 2 en el 65 %; el coche no tuvo ninguna pista C emparejada. Aquí se emparejó solo por distancia y seguramente se cogió otro eco a la misma distancia que la persona. FLAGS_C sigue sin descifrar; parece más relacionado con objetos quietos que reflejan mucho.

## Para la próxima sesión (radar en trípode)

- **Montaje:** a **0,5–1 m de altura**, nivelado y en la misma posición que en el coche. Marcar en el suelo **5, 10, 20, 30 y 50 m con un metro**.
- **Fantasmas:** 30 s sin nadie. ¿Desaparecen los cercanos al levantarlo? ¿Qué hay a 73 y 109 m?
- **Calibrar la distancia:** quieto 10 s en cada marca.
- **Apertura:** quieto 10 s en cada punto a 15 m y a 30 m: centro y luego 2, 4, 6, 8 y 10 m a cada lado.
- **Tapado largo:** 2 minutos con la mano, otros 2 con un trapo y otros 2 con algo metálico. ¿Salta algún aviso de bloqueo?
- **FLAGS_C:** persona quieta, persona andando y un objeto quieto (silla, cubo) en el mismo sitio, para confirmar lo de los bits 6–7. *(Hecho en el trípode: la hipótesis no se confirmó; ver la corrección de arriba.)*
- **Objeto grande** cuando se pueda (un coche).
