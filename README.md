# PINKU OCR · Escáner de velas multiestrategia (solo DEMO)

Escáner de escritorio que **lee un gráfico de velas por visión artificial** (no por API del broker),
detecta entre **5 y 10 velas** y calcula un **consenso porcentual** con 10 estrategias clásicas.

> ⚠️ **No ejecuta operaciones, no se conecta a ningún broker y no pide credenciales.**
> Es una herramienta de análisis y estudio en modo demo. Los mercados OTC y las opciones binarias
> son de alto riesgo: nada aquí garantiza resultados.

Diseño: tema **PINKUBURAKKU / WoW RPG HUD** en rosa, negro y dorado.

---

## 1. Arranque rápido (Windows)

1. Instala **Python 3.11+** (marca “Add Python to PATH”).
2. Elige una de las dos interfaces:
   - **Widget de escritorio (recomendado):** doble clic en **`start_widget.bat`**.
     Crea `.venv`, instala dependencias y abre un HUD compacto siempre visible, sin navegador.
   - **Panel web:** doble clic en **`start.bat`**.
     Abre el panel en `http://127.0.0.1:8090`.
3. La primera vez puede tardar 1–3 minutos instalando dependencias.

Arranque manual:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

rem Widget de escritorio
.venv\Scripts\python.exe run_widget.py

rem Panel web
.venv\Scripts\python.exe run.py
```

También puedes usar `run.py --widget` para abrir el widget desde el mismo lanzador.

Opciones del panel web: `run.py --port 8091 --no-browser` · `run.py --host 0.0.0.0` para verlo desde el móvil
en tu LAN (sin autenticación: úsalo solo en redes de confianza).

---

## 2. Widget de escritorio (PySide6)

El widget es una ventana flotante, sin bordes y **siempre visible**, pensada para dejar el gráfico
del broker a la vista. No necesita servidor HTTP: usa el mismo motor de visión, los mismos ajustes
(`data/settings.json`) y el mismo diario SQLite que el panel web.

- **Tamaño compacto:** 344 × 397 DIP (aproximadamente 12,5 % de una pantalla 1920 × 1080 al 125 %).
- **Modo mini:** 344 × 70 DIP. Doble clic en el widget o botón `—` para alternar.
- **Arrastre:** mantén pulsado el fondo de la tarjeta y muévelo donde quieras.
- **Bandeja del sistema:** el botón `×` lo oculta; el icono de la bandeja permite mostrarlo,
  escanear, calibrar, abrir ajustes, activar EN VIVO, cambiar a mini o salir.
- **Atajo global:** `Ctrl+Alt+S` escanea y muestra el widget. Si esa combinación está ocupada,
  usa `Ctrl+Shift+S`.
- **Una sola instancia:** si ya está abierto, el lanzador avisa en lugar de duplicarlo.
- **Registro de errores:** `data/widget.log`.

### Escanear el gráfico

1. Abre IQ Option/Quotex y deja el gráfico visible.
2. Pulsa **⌖ ZONA** y arrastra un recuadro alrededor de las velas.
3. Pulsa **✦ ESCANEAR** o activa **EN VIVO**.
4. Si el widget se solapa con la zona calibrada, se oculta un instante durante la captura para no
   contaminar la imagen y reaparece al terminar.

También puedes usar **IMAGEN** para subir un PNG/JPG, arrastrar una captura al widget o pegar con
`Ctrl+V`. El botón **DEMO** carga un gráfico sintético. El menú contextual (clic derecho) incluye
**Ver última captura**, **Ajustes**, **Modo mini** y **Salir**.

Los botones **✓ GANÉ / ✕ PERDÍ** registran el resultado manualmente en el diario local. No envían
nada al broker. El widget es solo una herramienta de análisis en modo demo.

---

## 3. Panel web

El panel web (`start.bat`) muestra el mismo análisis en el navegador y comparte ajustes y diario con el widget.

### Calibrar la zona (recomendado)
1. Abre **IQ Option / Quotex** y pon el gráfico de velas en primer plano.
2. En PINKU OCR pulsa **◱ CALIBRAR ZONA**.
3. Se oscurece la pantalla: arrastra un recuadro **solo alrededor del gráfico**.
   - Incluye las velas, evita botones, menús, el eje de precios y anuncios.
   - `ESC` o clic derecho cancela.
4. Pulsa **◉ ESCANEAR** o activa **▶ EN VIVO**.

### Sin calibrar
- **Subir imagen**: botón `⇧ SUBIR IMAGEN` o arrastra una captura al panel.
- **Pegar**: `Ctrl+V` con una captura del portapapeles.
- Al abrir la app sin zona calibrada se muestra un **gráfico sintético de demo**.

### Lectura de resultados
| Elemento | Significado |
|---|---|
| **CALL / PUT / ESPERAR** | Consenso final de las 10 estrategias. `ESPERAR` = sin ventaja clara o calidad baja. |
| **Fuerza** | Magnitud del consenso (0–100 %). |
| **Calidad** | Confianza de la lectura: velas detectadas, consistencia de anchos y cuerpos. |
| **CALL / PUT %** | Reparto ponderado de votos. |
| **Consejo de estrategias** | Voto y confianza de cada estrategia, ordenado por peso. |
| **Vigente / expirada** | La señal caduca según la temporalidad; vuelve a escanear. |
| **GANÓ / PERDIÓ** | Registro manual para medir tu winrate. No envía nada al broker. |

La **última vela en curso** se marca en rosa; su patrón puede cambiar hasta que cierre.

---

## 4. Estrategias incluidas

1. **Tendencia EMA** (rápida vs lenta, normalizada por ATR)
2. **Momentum 3V** (desplazamiento neto)
3. **Pin Bar** (mecha dominante / rechazo)
4. **Envolvente** (engulfing alcista/bajista)
5. **Fuerza de cierre** (posición del cierre en el rango)
6. **RSI táctico** (sobrecompra/sobreventa)
7. **Soporte / Resistencia** (posición en el rango reciente)
8. **Racha** (agotamiento tras 3+ velas iguales)
9. **Estrella de 3 velas** (giro confirmado)
10. **Pinzas** (doble suelo/techo con mechas similares)

Cada una devuelve dirección, confianza 0–100 y un peso. El consenso es una media ponderada:

```
score = Σ(peso × confianza × dirección) / Σ(peso × confianza)
CALL% = (score + 1) × 50
```

Filtros configurables (ajustes): fuerza mínima y calidad mínima. Si no se superan, la señal queda en
**ESPERAR** aunque haya dirección.

---

## 5. Cómo detecta las velas

1. Máscaras HSV para verdes y rojos (cuerpos + mechas).
2. Proyección por columna para agrupar píxeles en velas.
3. Separación de velas pegadas por mínimos de densidad.
4. Reconstrucción OHLC: filas anchas = cuerpo, filas finas = mechas.
5. Normalización a unidades de precio y cálculo de calidad de lectura.

Funciona mejor con:
- Velas **verdes y rojas sólidas** (estilo IQ Option / Quotex).
- Zoom medio/alto (cuerpos de 8 px o más).
- Fondo oscuro y sin filtros de color.
- Zona recortada que no incluya botones verdes/rojos (Comprar/Vender).

No lee texto ni precios por OCR: reconstruye la geometría de las velas. Por eso no necesita
credenciales ni conexión con el broker.

---

## 6. Estructura

```
pinku-ocr/
├─ app.py                 API local FastAPI (sin endpoints de trading)
├─ run.py                 arranque del panel web o `--widget`
├─ run_widget.py          arranque directo del widget de escritorio
├─ start.bat              instalación y ejecución del panel web
├─ start_widget.bat       instalación y ejecución del widget
├─ core/
│  ├─ capture.py          captura de región con mss
│  ├─ region_select.py    overlay Tkinter para el panel web
│  ├─ detector.py         visión: imagen → velas OHLC
│  ├─ strategies.py       10 estrategias
│  ├─ engine.py           consenso + calidad + anotación
│  ├─ journal.py          SQLite local (señales y resultados)
│  ├─ synthetic.py        gráfico de demo / tests
│  └─ config.py           ajustes locales
├─ overlay/               widget PySide6 (HUD, mini, bandeja, atajo)
│  ├─ app.py              arranque, bandeja, atajo global, instancia única
│  ├─ widget.py           interfaz compacta y lógica de escaneo
│  ├─ region.py           selector de zona DPI-aware
│  ├─ components.py       tarjeta, barras y métricas dibujadas con Qt
│  ├─ theme.py            tema rosa/oro compartido
│  ├─ settings_dialog.py  ajustes compactos
│  └─ state.py            posición y modo persistidos
├─ web/                   panel (HTML/CSS/JS, tema WoW pink/gold)
├─ tests/                 tests de detector, estrategias y widget
├─ tools/make_demo_chart.py
├─ tools/render_widget.py  capturas de revisión del widget
├─ data/                  settings.json, diario, overlay.json y widget.log
└─ assets/demo_iq_option.png
```

Endpoints principales: `/api/scan/live`, `/api/scan/upload`, `/api/scan/demo`,
`/api/region/select`, `/api/settings`, `/api/journal`. Documentación en `/api/docs`.

---

## 7. Tests

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Verifican detección de velas sintéticas, consistencia OHLC, estrategias, formato del widget,
conversión de imágenes Qt/OpenCV y un escaneo DEMO del widget en modo offscreen.

---

## 8. Problemas frecuentes

| Problema | Solución |
|---|---|
| “No encontre velas verdes/rojas” | Acerca el zoom, recorta solo el gráfico, evita velas huecas/grises. |
| “No pude capturar la pantalla” | Ejecuta la app en tu sesión de escritorio (no como servicio) y revisa el escalado DPI. |
| La zona no coincide | Vuelve a calibrar; el overlay es DPI-aware, pero algunos brokers con zoom del sistema pueden requerir recalibrar. |
| El modo en vivo no avanza | La zona debe incluir la vela actual; sube el intervalo o el zoom. |
| El widget no aparece | Búscalo en la bandeja del sistema. Si no hay bandeja, ejecuta `start_widget.bat` de nuevo. |
| El atajo no responde | Prueba `Ctrl+Shift+S`; otra app puede tener ocupado `Ctrl+Alt+S`. |
| El widget tapa la zona | Muévelo fuera del gráfico o usa el modo mini; al capturar se oculta solo si se solapa. |
| Error al abrir el widget | Revisa `data/widget.log` y confirma `start_widget.bat` (instala PySide6). |
| Puerto ocupado | `run.py --port 8091`. |
| Sin fuentes bonitas | El panel funciona igual; usa fallback si no hay internet para Google Fonts. |

---

## 9. Añadir una estrategia

En `core/strategies.py` crea una función con la firma:

```python
def _mi_estrategia(o, h, l, c, bull, atr) -> StrategyResult
```

y añádela a la tupla `STRATEGIES`. El motor la incluirá automáticamente en el consenso y en el panel.

---

## 10. Aviso

Este proyecto es **educativo y de demostración**. No es asesoría financiera, no garantiza aciertos y
no debe usarse con dinero real. Las opciones binarias/OTC tienen riesgo de pérdida total y están
restringidas en muchos países.
