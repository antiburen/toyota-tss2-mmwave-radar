# Toyota TSS2 mmWave Radar

**Turn a junkyard Toyota Safety Sense 2.0 front radar (Denso 88210-33120, 77 GHz) into a standalone mmWave detection radar.** It wakes the radar by emulating the TSS2 windscreen camera over CAN, decodes its tracks and shows them live in a web radar display. It runs on a Raspberry Pi with a CAN HAT on the bench, and on a custom ESP32-C6 carrier board designed for battery-powered field use. The long-term goal is a rotating "military-style" radar.

*[Versión en español más abajo](#español).*

![A car driving around the test field, tracked by the radar and replayed in the web display](docs/radar_car_demo.gif)

*Real data: a car driving around a 70 m field, recorded with the radar on a tripod and replayed in the web display (80 m range, ±60°). Hollow circles are tracks that the radar itself flags as not valid because they are outside its lane. Cyan means receding and amber approaching. The green dot at 73 m is the fence at the end of the field.*

## What works

- **Radar wake-up without the car.** The radar only reports targets when it hears its matching camera on the private CAN bus. [`camara.py`](radar_toyota/camara.py) generates those messages (0x128, 0x130, 0x160/0x161, 0x240–0x248, 0x440/0x441) with Toyota checksums and counters. The camera data must come from the same market as the radar: a European radar paired with an Asian camera logs DTC U030557.
- **Live web display** ([`pantalla.py`](radar_toyota/pantalla.py) + [`pantalla.html`](radar_toyota/pantalla.html)), served over Server-Sent Events at 20 Hz:
  - sector view and track table;
  - colour by motion: approaching, receding, or crossing;
  - "real" speed estimated from track displacement, because the radar only reports radial speed;
  - optional display of tracks the radar flags as not valid.

  ![Web radar display: sector view, controls and track table](docs/web_display.png)
- **UDS diagnostics** on the vehicle bus (0x750/0x758, extended address 0x0F): software ID, DTCs, live data DIDs.
- **ESP32-C6 firmware** ([`firmware_esp32/`](firmware_esp32)) that replaces the Pi: camera emulation, track decoding, its own Wi-Fi access point serving the same display, battery monitoring and UDS diagnostics. It has been tested on a PC against the field recordings but not yet against a real radar.
- **ESP32-C6 carrier board** ([`placa/`](placa)), generated from a Python script in KiCad 10:
  - two CAN transceivers (TJA1051) and a protected 12 V input;
  - a 5 V buck converter;
  - a TMC2209 stepper socket, servo and home-switch headers;
  - JLCPCB and PCBWay fabrication files.

  It is routed and has passed an independent review, but has not been fabricated yet.

  ![ESP32-C6 carrier board, top render](placa/render/v1_ruteada_top.png)
- **Field recordings and analysis**: raw `candump` logs of both buses plus the decoded tracks, from two outdoor sessions ([`radar_toyota/registros/`](radar_toyota/registros)). There is also an offline [demo](radar_toyota/demo/demo_radar.html) that replays the key moments in the radar display.

## What we learned about the radar

| | Result |
|---|---|
| Range, walking person | Tracked continuously to about **70 m**, the end of the test field |
| Field of view, moving targets | About **±45°** |
| Valid flag | The radar marks as `VALID` only what is inside its "lane" of about **±1.5 m** around the boresight. Everything else, even a walking person or a passing car, comes out as `VALID = 0` with score 0, and openpilot's filter hides it |
| Stationary targets off-lane | Reported, but as not valid, mixed with vegetation and ground clutter |
| Speed | Radial only (Doppler). A person crossing in front reads about 0 m/s |
| Ghosts at 5–17 m | Ground returns where the bottom of the beam hits the ground. **Tilting the radar 3–5° upwards removes them** |
| Emulated vehicle speed | Does not change which tracks are valid. At 0 km/h it reports the most tracks |
| Covering the radar | All tracks vanish instantly. The status stays "OK" and no blockage flag appears within 20 s |
| Undecoded messages | 0x3D0–0x3D3 activate only while the radar is being rotated, probably horizontal alignment monitoring. One byte of 0x1A1 changes with tilt, probably vertical alignment. FLAGS_C, 0x1A2 and 0x1A3 are still open |

Details: [`radar_toyota/LEEME.md`](radar_toyota/LEEME.md) and the session reports in [`radar_toyota/registros/`](radar_toyota/registros).

## Hardware

- **Radar:** Denso 88210-33120 from a 2019 Toyota Corolla E21 hybrid (TSS2, firmware 8821F3301200). Other TSS2 radars may work with camera data from a matching car.
- **Option A, bench:** a Raspberry Pi 3B and a Waveshare 2-CH CAN HAT.
- **Option B, portable:** the ESP32-C6 carrier board in [`placa/`](placa) with an ESP32-C6-DevKitC-1-N8 or a Waveshare ESP32-C6-DEV-KIT-N8.
- **Power:** 12 V (10–16 V), with a **1 A fuse** on the radar supply. The radar draws about 0.4 A.
- **Connector:** Toyota housing 90980-12520 (Sumitomo TS 025 sealed, 8 ways), female terminals Sumitomo 8100-3455, wire seals 7165-1312.

### Radar connector pinout

![Radar connector pinout: both numberings, signals, Toyota codes and harness wire colours](docs/radar_connector_pinout.svg)

Official numbering (Toyota manual, sensor side) and the numbering used throughout this project's documentation (connector seen from the front, latch up). The two are mirror images.

| Official pin | Project pin | Signal |
|---|---|---|
| 8 | 5 | +12 V (IG) |
| 1 | 4 | Ground |
| 5 | 8 | Private CAN H (radar ↔ camera) |
| 6 | 7 | Private CAN L |
| 3 | 2 | Vehicle CAN H |
| 2 | 3 | Vehicle CAN L |
| 4 | 1 | Internal ground, leave unconnected |
| 7 | 6 | Not used |

Both buses run at 500 kbit/s.
- **Private bus:** the radar already contains a 120 Ω terminator, so it only needs one more.
- **Vehicle bus:** the radar does not terminate it, so it needs 120 Ω at each end.

### Bench wiring (Raspberry Pi + Waveshare 2-CH CAN HAT)

![Bench wiring diagram: radar, 12 V supply with 1 A fuse, CAN terminations and the CAN HAT (labels in Spanish)](radar_toyota/esquema_electrico.svg)

## Quick start (Raspberry Pi)

```bash
cd radar_toyota
./instalar.sh              # CAN HAT overlays, can0/can1 at 500 kbit/s on boot, Python packages
python3 pantalla.py        # emulates the camera and serves the display on http://radar.local:8080
./instalar_servicio.sh     # optional: start the display automatically on boot
```

Full guide, in Spanish: [`radar_toyota/LEEME.md`](radar_toyota/LEEME.md). ESP32 firmware build and flash: [`firmware_esp32/LEEME.md`](firmware_esp32/LEEME.md). Board design and ordering: [`placa/DISENO.md`](placa/DISENO.md).

## Repository layout

| Folder | Contents |
|---|---|
| [`radar_toyota/`](radar_toyota) | Pi software: camera emulator, display, UDS diagnostics, DBC files, wiring diagram, field recordings and tools |
| [`firmware_esp32/`](firmware_esp32) | ESP-IDF firmware for the ESP32-C6 board. The protocol code is portable C with PC tests against the recordings |
| [`placa/`](placa) | KiCad 10 carrier board, generator and fabrication scripts, Gerbers, BOM and placement files for JLCPCB and PCBWay |

## Credits and data sources

- Track and status message layouts: [opendbc](https://github.com/commaai/opendbc) by comma.ai (MIT), `toyota_tss2_adas.dbc`.
- Camera messages: the public [commaCarSegments](https://huggingface.co/datasets/commaai/commaCarSegments) dataset by comma.ai, from a UK 2019 Corolla with the same radar firmware.
- TSS-P bench ideas: [SamSkjord/toyota-radar-driver](https://github.com/SamSkjord/toyota-radar-driver).

## Disclaimer

This is an independent hobby project. It is not affiliated with or endorsed by Toyota or Denso. The radar transmits in the 76–77 GHz automotive band, so check your local radio regulations before operating it. Nothing here is meant for use in a vehicle or for any safety-related purpose. Use at your own risk.

## License

- **Software and documentation:** [MIT](LICENSE).
- **Hardware design** in `placa/`: [CERN-OHL-P-2.0](placa/LICENSE).
- **Third-party files** keep their own licences: see [NOTICE](NOTICE).

© 2026 [alvarod.es](https://alvarod.es)

---

## Español

**Un radar frontal Toyota Safety Sense 2.0 de desguace (Denso 88210-33120, 77 GHz) convertido en un radar de detección por ondas milimétricas que funciona solo.** Lo despierta emulando por CAN la cámara del parabrisas, decodifica sus pistas y las enseña en directo en una pantalla web de radar. En el banco funciona con una Raspberry Pi y un HAT CAN, y para usarlo en el campo con batería hay una placa propia con un ESP32-C6. La idea final es un radar giratorio de aspecto militar.

El GIF de arriba son datos reales: un coche dando la vuelta a una explanada de 70 m, grabado con el radar en un trípode y reproducido en la pantalla web.
- **Círculos huecos:** pistas que el propio radar marca como no válidas porque están fuera de su carril.
- **Colores:** cian, se aleja; ámbar, se acerca.
- **Punto verde a 73 m:** la verja del fondo.

- **Qué funciona y qué hemos aprendido:** las tablas de arriba. En resumen:
  - sigue a una persona hasta unos 70 m;
  - ve lo que se mueve en unos ±45°;
  - solo da por válido lo que está en su carril de ±1,5 m;
  - mide solo la velocidad radial;
  - los fantasmas son el suelo y se quitan inclinándolo 3–5° hacia arriba.
- **Documentación:** toda la detallada está en español.
  - [`radar_toyota/LEEME.md`](radar_toyota/LEEME.md): montaje en banco, despertar el radar, pantalla, esquema eléctrico, mensajes descifrados y pruebas de campo.
  - [`firmware_esp32/LEEME.md`](firmware_esp32/LEEME.md): firmware del ESP32-C6.
  - [`placa/DISENO.md`](placa/DISENO.md): diseño de la placa y cómo pedirla.
- **Numeración de pines:** la documentación usa la numeración del conector visto de frente, con la pestaña arriba, y pone la oficial entre paréntesis. Ver la tabla de arriba.
- **Licencia:** MIT para el software y CERN-OHL-P-2.0 para la placa.
- **Aviso:** proyecto personal, sin relación con Toyota ni Denso. Emite en 76–77 GHz, así que revisa la normativa de tu país. No es para usarlo en un vehículo.
