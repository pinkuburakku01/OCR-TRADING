/* =========================================================
   PINKU OCR · lógica del panel
   Todo es local: captura la zona, analiza y muestra el consenso.
   No existe ninguna llamada de compra/venta.
   ========================================================= */

'use strict';

const $ = (id) => document.getElementById(id);

const state = {
    settings: null,
    result: null,
    stats: null,
    live: false,
    liveTimer: null,
    countdownTimer: null,
    busy: false,
    toastTimer: null,
    audioCtx: null,
    lastDirection: null,
    marked: null,
};

const SOURCE_LABEL = {
    live: 'EN VIVO',
    upload: 'CAPTURA',
    demo: 'DEMO VISUAL',
};

const SOURCE_BADGE = {
    live: 'LIVE',
    upload: 'IMAGEN',
    demo: 'DEMO',
};

/* ----------------------------- utilidades ----------------------------- */

function esc(value) {
    return String(value ?? '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#39;');
}

function clamp(value, low, high) {
    return Math.max(low, Math.min(high, value));
}

function fmtTimeframe(seconds) {
    const value = Number(seconds) || 60;
    if (value < 60) return `${value} s`;
    const minutes = value / 60;
    return `${Number.isInteger(minutes) ? minutes : minutes.toFixed(1)} min`;
}

function fmtRegion(region) {
    if (!region) return 'Sin calibrar';
    return `${region.width}×${region.height} px`;
}

function fmtClock(ms) {
    if (!ms) return '--:--:--';
    return new Date(ms).toLocaleTimeString('es-ES', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
    });
}

function toast(message, kind = '', timeout = 3400) {
    const el = $('toast');
    el.textContent = message;
    el.className = 'toast show' + (kind ? ` ${kind}` : '');
    clearTimeout(state.toastTimer);
    if (timeout > 0) {
        state.toastTimer = setTimeout(() => {
            el.className = 'toast' + (kind ? ` ${kind}` : '');
        }, timeout);
    }
}

async function api(path, options = {}) {
    const res = await fetch(path, options);
    let data = null;
    try {
        data = await res.json();
    } catch (_) {
        data = null;
    }
    if (!res.ok) {
        const raw = data && (data.error || data.detail);
        const message = typeof raw === 'string' ? raw : 'No pude completar la operación.';
        const error = new Error(message);
        error.code = data && data.code;
        error.status = res.status;
        throw error;
    }
    return data;
}

/* ----------------------------- sonido ----------------------------- */

function ensureAudio() {
    if (!navigator.userActivation || !navigator.userActivation.hasBeenActive) return null;
    if (!state.audioCtx) {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return null;
        state.audioCtx = new Ctx();
    }
    if (state.audioCtx.state === 'suspended') {
        state.audioCtx.resume().catch(() => {});
    }
    return state.audioCtx;
}

function beep(direction) {
    if (!state.settings || !state.settings.audio) return;
    const ctx = ensureAudio();
    if (!ctx) return;
    const tones = direction === 'CALL' ? [520, 780] : direction === 'PUT' ? [440, 280] : [330];
    const start = ctx.currentTime;
    tones.forEach((freq, index) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.value = freq;
        const at = start + index * 0.11;
        gain.gain.setValueAtTime(0.0001, at);
        gain.gain.exponentialRampToValueAtTime(0.11, at + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.16);
        osc.connect(gain).connect(ctx.destination);
        osc.start(at);
        osc.stop(at + 0.2);
    });
}

/* ----------------------------- ajustes ----------------------------- */

function applySettings(settings) {
    if (!settings) return;
    state.settings = settings;

    $('asset-label').textContent = settings.asset || '—';
    $('tf-label').textContent = fmtTimeframe(settings.timeframe);
    $('candles-label').textContent = String(settings.candle_count);
    $('region-label').textContent = fmtRegion(settings.region);

    $('set-asset').value = settings.asset || '';
    $('set-broker').value = settings.broker || 'IQ Option';
    $('set-timeframe').value = String(settings.timeframe || 60);
    $('set-candles').value = String(settings.candle_count || 7);
    $('set-interval').value = String(settings.scan_interval || 8);
    $('set-validity').value = String(settings.validity_seconds || 60);
    $('set-strength').value = String(settings.min_strength ?? 15);
    $('set-quality').value = String(settings.quality_gate ?? 30);
    $('set-audio').checked = Boolean(settings.audio);
    $('set-region-text').textContent = settings.region
        ? `${settings.region.width}×${settings.region.height} px · x:${settings.region.left} y:${settings.region.top}`
        : 'Sin calibrar';

    syncRangeOutputs();
}

function syncRangeOutputs() {
    $('out-candles').textContent = $('set-candles').value;
    $('out-interval').textContent = `${$('set-interval').value} s`;
    $('out-validity').textContent = `${$('set-validity').value} s`;
    $('out-strength').textContent = `${$('set-strength').value}%`;
    $('out-quality').textContent = `${$('set-quality').value}%`;
}

/* ----------------------------- render ----------------------------- */

function setScanning(on) {
    $('preview-box').classList.toggle('scanning', on);
    $('btn-scan').classList.toggle('busy', on);
}

function showPreviewMessage(message) {
    $('preview-img').hidden = true;
    $('preview-img').removeAttribute('src');
    $('preview-empty').hidden = false;
    const p = $('preview-empty').querySelector('p');
    if (p) p.textContent = message;
}

function resetExpired() {
    const stage = $('signal-stage');
    stage.classList.remove('expired');
    $('countdown').classList.remove('expired');
    const sub = $('signal-sub');
    if (sub.dataset.base) sub.textContent = sub.dataset.base;
}

function renderSignal(data) {
    if (!data || !data.ok) {
        const message = (data && data.error) || 'No pude analizar la imagen.';
        toast(message, 'error', 5200);
        showPreviewMessage(message);
        $('preview-status').textContent = message;
        $('preview-status').classList.add('show');
        return;
    }

    state.result = data;
    state.marked = null;
    resetExpired();

    const signal = data.signal;
    const direction = signal.direction;
    const source = data.source || 'upload';

    // Preview
    if (data.image) {
        $('preview-img').src = data.image;
        $('preview-img').hidden = false;
        $('preview-empty').hidden = true;
    }
    $('preview-badge').hidden = false;
    $('preview-badge').textContent = SOURCE_BADGE[source] || 'SCAN';
    $('preview-status').textContent =
        `${data.elapsed_ms ?? '—'} ms · ${data.meta.detected_total}/${data.meta.candle_count} velas · ` +
        `${data.meta.image_width}×${data.meta.image_height} px`;
    $('preview-status').classList.add('show');

    // Encabezado / fuente
    $('source-label').textContent = `${SOURCE_LABEL[source] || 'ESCANEO'} · ${fmtClock(data.scanned_ms)}`;
    $('oracle-time').textContent = fmtClock(data.scanned_ms);

    // Escenario principal
    const stage = $('signal-stage');
    stage.dataset.dir = direction;

    $('signal-main').textContent = direction;
    $('signal-kicker').textContent =
        direction === 'ESPERAR'
            ? 'SIN VENTAJA CLARA'
            : `SEÑAL ${signal.expiry.toUpperCase()} · CALIDAD ${signal.quality}`;

    const sub = $('signal-sub');
    let subText;
    if (direction === 'ESPERAR') {
        subText = signal.strength < (state.settings?.min_strength ?? 15)
            ? 'El consenso no supera el umbral mínimo.'
            : 'El consejo de estrategias está dividido.';
    } else {
        subText = `${signal.strength.toFixed(0)}% de fuerza · ${signal.agreement.toFixed(0)}% de acuerdo · ${signal.active} estrategias activas`;
    }
    sub.textContent = subText;
    sub.dataset.base = subText;

    // Barras
    $('strength-label').textContent = `${signal.strength.toFixed(0)}%`;
    $('strength-fill').style.width = `${clamp(signal.strength, 0, 100)}%`;
    $('call-pct').textContent = `${signal.call_pct.toFixed(1)}%`;
    $('put-pct').textContent = `${signal.put_pct.toFixed(1)}%`;
    $('call-bar').style.width = `${clamp(signal.call_pct, 0, 100)}%`;
    $('put-bar').style.width = `${clamp(signal.put_pct, 0, 100)}%`;

    $('bar-consensus').style.width = `${clamp(signal.call_pct, 0, 100)}%`;
    $('bar-consensus-text').textContent =
        `CONSENSO · CALL ${signal.call_pct.toFixed(0)}% / PUT ${signal.put_pct.toFixed(0)}%`;
    $('bar-quality').style.width = `${clamp(signal.quality_score, 0, 100)}%`;
    $('bar-quality-text').textContent =
        `CALIDAD ${signal.quality} · ${signal.quality_score.toFixed(0)}%`;

    $('stat-candles').textContent = String(data.meta.analyzed ?? Math.min(data.meta.detected_total ?? data.candles.length, data.meta.candle_count ?? 99));

    // Botones de resultado (solo señales reales guardadas, no la demo)
    const canMark = source !== 'demo' && direction !== 'ESPERAR' && Boolean(data.id);
    $('btn-win').disabled = !canMark;
    $('btn-loss').disabled = !canMark;

    // Notas del oráculo
    const notes = [];
    if (source === 'demo') {
        notes.push('Vista sintética de demostración: no se guarda en el historial.');
    }
    if (signal.notes && signal.notes.length) {
        notes.push(...signal.notes);
    }
    if (!notes.length) {
        notes.push('Análisis estadístico de 10 estrategias sobre 5–10 velas. No es consejo financiero.');
    }
    $('oracle-note').textContent = notes.join(' ');

    // Asesor de la cámara
    const top = [...data.strategies]
        .filter((item) => item.direction !== 0)
        .sort((a, b) => b.weight * b.confidence - a.weight * a.confidence)
        .slice(0, 2);
    const advisorText = top.length
        ? `Mayor peso: ${top.map((item) => `${item.name} ${item.label} (${item.confidence.toFixed(0)}%)`).join(' · ')}. ` +
          `Última vela ${signal.last?.bullish ? 'alcista' : 'bajista'}${signal.last?.forming ? ' (en curso)' : ''}.`
        : 'No hay estrategias con dirección clara en este momento.';
    $('advisor-text').textContent = advisorText;

    renderStrategies(data.strategies, signal);
    startCountdown();

    // Aviso sonoro solo cuando cambia la dirección
    const changed = state.lastDirection !== null && state.lastDirection !== direction;
    if (changed) beep(direction);
    state.lastDirection = direction;
}

function renderStrategies(strategies, signal) {
    const list = $('strategy-list');
    const sorted = [...strategies].sort((a, b) => {
        const aNeutral = a.direction === 0 ? 1 : 0;
        const bNeutral = b.direction === 0 ? 1 : 0;
        if (aNeutral !== bNeutral) return aNeutral - bNeutral;
        return b.weight * b.confidence - a.weight * a.confidence;
    });

    $('strat-count').textContent = String(signal.active ?? sorted.filter((s) => s.direction !== 0).length);

    list.innerHTML = sorted.map((item) => {
        const dirClass = item.direction > 0 ? 'dir-call' : item.direction < 0 ? 'dir-put' : 'dir-neutral';
        const label = item.direction > 0 ? 'CALL' : item.direction < 0 ? 'PUT' : 'NEUTRAL';
        const confidence = clamp(Number(item.confidence) || 0, 0, 100);
        return `
            <div class="quest-item ${dirClass}">
                <div class="quest-icon" aria-hidden="true">${esc(item.icon)}</div>
                <div class="quest-main">
                    <div class="quest-top">
                        <span class="quest-name">${esc(item.name)}</span>
                        <span class="quest-chip">${label}</span>
                    </div>
                    <div class="quest-detail" title="${esc(item.detail)}">${esc(item.detail)}</div>
                    <div class="quest-bar"><i style="width:${confidence}%"></i></div>
                </div>
                <div class="quest-conf">${confidence.toFixed(0)}%</div>
            </div>`;
    }).join('');
}

function startCountdown() {
    clearInterval(state.countdownTimer);
    tickCountdown();
    state.countdownTimer = setInterval(tickCountdown, 200);
}

function tickCountdown() {
    const signal = state.result && state.result.signal;
    if (!signal) return;
    const left = Math.max(0, signal.valid_until_ms - Date.now());
    const totalSeconds = Math.ceil(left / 1000);
    const mm = String(Math.floor(totalSeconds / 60)).padStart(2, '0');
    const ss = String(totalSeconds % 60).padStart(2, '0');
    const countdown = $('countdown');
    const expired = left <= 0;

    countdown.textContent = expired ? 'SEÑAL EXPIRADA · RE-ESCANEA' : `VIGENTE ${mm}:${ss}`;
    countdown.classList.toggle('expired', expired);
    $('signal-stage').classList.toggle('expired', expired);

    const sub = $('signal-sub');
    if (expired && signal.direction !== 'ESPERAR') {
        sub.textContent = state.live ? 'Señal expirada — esperando el siguiente escaneo…' : 'Señal expirada — vuelve a escanear.';
    } else if (!expired && sub.dataset.base) {
        sub.textContent = sub.dataset.base;
    }
}

function renderStats(stats) {
    if (!stats) return;
    state.stats = stats;
    $('stat-wins').textContent = String(stats.wins ?? 0);
    $('stat-losses').textContent = String(stats.losses ?? 0);
    $('stat-winrate').textContent = `${(stats.winrate ?? 0).toFixed(1)}%`;
}

function renderHistory(payload) {
    const list = $('history-list');
    const signals = (payload && payload.signals) || [];
    renderStats(payload && payload.stats);

    if (!signals.length) {
        list.innerHTML = '<div class="empty-hint">Aún no hay señales guardadas. Escanea en vivo o sube una captura.</div>';
        return;
    }

    list.innerHTML = signals.map((item) => {
        const direction = item.direction || 'ESPERAR';
        const dirClass = direction === 'CALL' ? 'dir-call' : direction === 'PUT' ? 'dir-put' : 'dir-wait';
        let resultHtml = '';
        if (item.result === 'win') {
            resultHtml = '<span class="badge win">WIN</span>';
        } else if (item.result === 'loss') {
            resultHtml = '<span class="badge loss">LOSS</span>';
        } else if (direction !== 'ESPERAR') {
            resultHtml = `
                <button class="mini-btn win" data-id="${esc(item.id)}" data-result="win" title="Marcar ganó">✓</button>
                <button class="mini-btn loss" data-id="${esc(item.id)}" data-result="loss" title="Marcar perdió">✕</button>`;
        } else {
            resultHtml = '<span class="badge pending">—</span>';
        }
        return `
            <div class="history-row">
                <span class="history-time">${fmtClock(item.scanned_ms).slice(0, 8)}</span>
                <span class="history-asset" title="${esc(item.asset)}">${esc(item.asset || '—')}</span>
                <span class="history-dir ${dirClass}">${direction === 'ESPERAR' ? 'WAIT' : direction}</span>
                <span class="history-strength">${(item.strength ?? 0).toFixed(0)}%</span>
                <span class="history-result">${resultHtml}</span>
            </div>`;
    }).join('');
}

/* ----------------------------- acciones ----------------------------- */

async function loadJournal() {
    try {
        const payload = await api('/api/journal?limit=40');
        renderHistory(payload);
    } catch (error) {
        toast(`No pude cargar el historial: ${error.message}`, 'error');
    }
}

async function scanDemo(silent = false) {
    try {
        const count = state.settings?.candle_count || 7;
        const data = await api(`/api/scan/demo?candle_count=${count}`, { method: 'POST' });
        renderSignal(data);
        if (!silent) toast('Vista de demostración analizada.', '', 2200);
    } catch (error) {
        if (!silent) toast(error.message, 'error');
    }
}

async function scanLive(silent = false) {
    if (state.busy) return;
    if (!state.settings?.region) {
        if (!silent) toast('Primero calibra la zona del gráfico.', 'warn');
        return;
    }
    state.busy = true;
    setScanning(true);
    try {
        const data = await api('/api/scan/live', { method: 'POST' });
        renderSignal(data);
        if (!silent) toast('Zona capturada y analizada.', '', 1800);
    } catch (error) {
        if (error.code === 'NO_REGION') stopLive();
        if (!silent) toast(error.message, 'error', 4800);
        else {
            $('preview-status').textContent = error.message;
            $('preview-status').classList.add('show');
        }
    } finally {
        state.busy = false;
        setScanning(false);
    }
}

async function uploadFile(file) {
    if (!file) return;
    if (!file.type.startsWith('image/')) {
        toast('El archivo debe ser una imagen PNG o JPG.', 'warn');
        return;
    }
    const form = new FormData();
    form.append('file', file);
    if (state.settings) {
        form.append('asset', state.settings.asset);
        form.append('timeframe', state.settings.timeframe);
        form.append('candle_count', state.settings.candle_count);
    }
    setScanning(true);
    try {
        const data = await api('/api/scan/upload', { method: 'POST', body: form });
        renderSignal(data);
        if (data.ok) {
            toast('Captura analizada.', '', 2000);
            loadJournal();
        }
    } catch (error) {
        toast(error.message, 'error', 5200);
    } finally {
        setScanning(false);
    }
}

async function calibrateZone() {
    const buttons = [$('btn-calibrate'), $('btn-calibrate-2')].filter(Boolean);
    buttons.forEach((button) => button.classList.add('busy'));
    toast('Dibuja el recuadro sobre el gráfico en pantalla…', 'warn', 0);
    try {
        const res = await api('/api/region/select', { method: 'POST' });
        applySettings(res.settings);
        toast(`Zona calibrada: ${fmtRegion(res.region)}`, '', 3000);
        await scanLive(true);
    } catch (error) {
        toast(error.message, 'error', 4600);
    } finally {
        buttons.forEach((button) => button.classList.remove('busy'));
    }
}

async function clearRegion() {
    try {
        const res = await api('/api/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ region: null }),
        });
        applySettings(res.settings);
        stopLive();
        toast('Zona de captura eliminada.', '', 2600);
    } catch (error) {
        toast(error.message, 'error');
    }
}

function startLive() {
    if (!state.settings?.region) {
        toast('Primero calibra la zona del gráfico con “CALIBRAR ZONA”.', 'warn', 4200);
        return;
    }
    if (state.live) return;
    state.live = true;
    $('btn-live').classList.add('active');
    $('live-label').textContent = 'DETENER';
    scanLive(true);
    const seconds = Math.max(3, Number(state.settings.scan_interval) || 8);
    state.liveTimer = setInterval(() => {
        if (!state.busy) scanLive(true);
    }, seconds * 1000);
    toast(`Modo en vivo activado · cada ${seconds} s`, '', 2400);
}

function stopLive() {
    if (state.liveTimer) clearInterval(state.liveTimer);
    state.liveTimer = null;
    if (state.live) toast('Modo en vivo detenido.', '', 2000);
    state.live = false;
    $('btn-live').classList.remove('active');
    $('live-label').textContent = 'EN VIVO';
}

async function markCurrent(result) {
    const data = state.result;
    if (!data || !data.id || data.source === 'demo') return;
    try {
        const res = await api('/api/journal/result', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: data.id, result }),
        });
        state.marked = result;
        $('btn-win').disabled = true;
        $('btn-loss').disabled = true;
        renderStats(res.stats);
        toast(result === 'win' ? 'Registrado: GANÓ ✓' : 'Registrado: PERDIÓ ✕', result === 'win' ? '' : 'warn', 2400);
        loadJournal();
    } catch (error) {
        toast(error.message, 'error');
    }
}

async function markHistory(id, result) {
    try {
        const res = await api('/api/journal/result', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id, result }),
        });
        renderStats(res.stats);
        toast('Resultado guardado.', '', 1800);
        loadJournal();
    } catch (error) {
        toast(error.message, 'error');
    }
}

/* ----------------------------- drawer ----------------------------- */

function openDrawer() {
    $('drawer').classList.add('open');
    $('drawer').setAttribute('aria-hidden', 'false');
    $('drawer-backdrop').hidden = false;
}

function closeDrawer() {
    $('drawer').classList.remove('open');
    $('drawer').setAttribute('aria-hidden', 'true');
    $('drawer-backdrop').hidden = true;
}

async function saveSettings() {
    const payload = {
        asset: $('set-asset').value.trim() || 'EUR/USD (OTC)',
        broker: $('set-broker').value,
        timeframe: Number($('set-timeframe').value),
        candle_count: Number($('set-candles').value),
        scan_interval: Number($('set-interval').value),
        validity_seconds: Number($('set-validity').value),
        min_strength: Number($('set-strength').value),
        quality_gate: Number($('set-quality').value),
        audio: $('set-audio').checked,
    };
    try {
        const res = await api('/api/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        applySettings(res.settings);
        closeDrawer();
        toast('Ajustes guardados.', '', 2200);
        if (state.live) {
            stopLive();
            startLive();
        }
    } catch (error) {
        toast(error.message, 'error');
    }
}

/* ----------------------------- eventos ----------------------------- */

function bindEvents() {
    $('btn-scan').addEventListener('click', () => {
        if (state.settings?.region) scanLive();
        else {
            toast('Calibra la zona del gráfico o sube una captura.', 'warn', 3800);
            scanDemo(true);
        }
    });

    $('btn-live').addEventListener('click', () => {
        if (state.live) stopLive();
        else startLive();
    });

    $('btn-calibrate').addEventListener('click', calibrateZone);
    $('btn-calibrate-2').addEventListener('click', calibrateZone);
    $('btn-clear-region').addEventListener('click', clearRegion);

    $('btn-upload').addEventListener('click', () => $('file-input').click());
    $('file-input').addEventListener('change', (event) => {
        const file = event.target.files && event.target.files[0];
        uploadFile(file);
        event.target.value = '';
    });

    $('btn-settings').addEventListener('click', openDrawer);
    $('btn-close-drawer').addEventListener('click', closeDrawer);
    $('drawer-backdrop').addEventListener('click', closeDrawer);
    $('btn-save-settings').addEventListener('click', saveSettings);

    $('btn-win').addEventListener('click', () => markCurrent('win'));
    $('btn-loss').addEventListener('click', () => markCurrent('loss'));
    $('btn-refresh').addEventListener('click', loadJournal);

    $('history-list').addEventListener('click', (event) => {
        const button = event.target.closest('.mini-btn');
        if (!button) return;
        markHistory(button.dataset.id, button.dataset.result);
    });

    ['set-candles', 'set-interval', 'set-validity', 'set-strength', 'set-quality'].forEach((id) => {
        $(id).addEventListener('input', syncRangeOutputs);
    });

    // Drag & drop de capturas sobre la cámara
    const box = $('preview-box');
    ['dragenter', 'dragover'].forEach((name) => {
        box.addEventListener(name, (event) => {
            event.preventDefault();
            box.classList.add('drag-over');
        });
    });
    ['dragleave', 'dragend'].forEach((name) => {
        box.addEventListener(name, () => box.classList.remove('drag-over'));
    });
    box.addEventListener('drop', (event) => {
        event.preventDefault();
        box.classList.remove('drag-over');
        const file = event.dataTransfer.files && event.dataTransfer.files[0];
        uploadFile(file);
    });

    // Pegar captura desde el portapapeles
    window.addEventListener('paste', (event) => {
        const items = (event.clipboardData && event.clipboardData.items) || [];
        for (const item of items) {
            if (item.type.startsWith('image/')) {
                uploadFile(item.getAsFile());
                toast('Imagen pegada desde el portapapeles.', '', 2000);
                break;
            }
        }
    });

    window.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') closeDrawer();
        if (event.key === 'F5') {
            event.preventDefault();
            if (state.settings?.region) scanLive();
            else scanDemo(true);
        }
    });
}

/* ----------------------------- inicio ----------------------------- */

async function init() {
    bindEvents();
    try {
        const payload = await api('/api/settings');
        applySettings(payload.settings);
        await loadJournal();
        if (payload.settings.region) {
            await scanLive(true);
        } else {
            await scanDemo(true);
        }
    } catch (error) {
        toast(`No pude conectar con el servidor local: ${error.message}`, 'error', 7000);
        showPreviewMessage('Servidor local no disponible. Abre el proyecto con start.bat.');
    }
}

init();
