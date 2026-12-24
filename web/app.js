"use strict";
const $ = id => document.getElementById(id);
const set = (id, value) => {
    $(id).textContent = value
};
const all = q => Array.from(document.querySelectorAll(q));
const fmt = (v, n = 1, u = "") => v == null ? "—" : Number(v).toFixed(n) + u;
const labels = {
    overview: ["Live monitor", "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"],
    calibration: ["Calibration", "M12 2v4m0 12v4M2 12h4m12 0h4M20 12a8 8 0 1 1-16 0a8 8 0 1 1 16 0M14 12a2 2 0 1 1-4 0a2 2 0 1 1 4 0"],
    optics: ["Eye camera", "M2 12Q12 -3 22 12Q12 27 2 12M16 12a4 4 0 1 1-8 0a4 4 0 1 1 8 0"],
    motion: ["IMU & gestures", "M2 12h4l4-9 4 18 4-9h4"],
    output: ["Pointer & HID", "M8 3l12 10-6 1 3 6-3 1-3-6-5 4z"],
    session: ["Session log", "M5 3h14v18H5zM9 8h6m-6 4h6m-6 4h4"]
};
let page = 'overview',
    config, state, dirty = false,
    ended = false,
    history = [],
    lastEpoch = -1,
    timer, stage = false,
    fetching = false,
    previousMode;
const fields = {};
for (const [name, [title, d]] of Object.entries(labels)) {
    const b = document.createElement('button');
    b.id = 'nav-' + name;
    b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>';
    b.append(title);
    b.onclick = () => go(name);
    $('nav').append(b)
}

function go(name) {
    page = name;
    for (const key in labels) {
        $(key).hidden = key !== name;
        $('nav-' + key).classList.toggle('active', key === name)
    }
    set('title', labels[name][0]);
    window.scrollTo(0, 0);
    if (state) render(state)
}
all('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));

function toast(message) {
    clearTimeout(timer);
    set('toast', message);
    $('toast').hidden = false;
    timer = setTimeout(() => $('toast').hidden = true, 5200)
}
async function send(action, values = {}) {
    const resp = await fetch('/control', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-EyeGaze': config.token
        },
        body: JSON.stringify({
            action,
            ...values
        })
    });
    const result = await resp.json();
    if (!resp.ok) throw Error(result.error || 'Command failed');
    return result
}
const action = (cmd, data) => send(cmd, data).catch(e => toast(e.message));

function mark(value) {
    dirty = value;
    $('savebar').hidden = !dirty
}

function fill(cfg) {
    for (const [key, el] of Object.entries(fields)) {
        if (el.type === 'checkbox') el.checked = cfg[key];
        else el.value = cfg[key]
    }
}

function values() {
    const cfg = {};
    for (const [key, el] of Object.entries(fields)) {
        cfg[key] = el.type === 'checkbox' ? el.checked : el.type === 'number' ? el.valueAsNumber : el.value.trim()
    }
    return cfg
}
const groups = {
    Camera: ['camForm', 'Image processing', 'The input is centre-cropped to 4:3 and scaled to 640 × 480. Mirroring is optional. Brightness and contrast modify the frame before detection.'],
    IMU: ['imuForm', 'Sensor setup', 'Auto selects one recognised USB adapter. Select the correct port manually if needed. Enter signed axes without spaces. For X right, Y forward, Z up use 1,-3,2.'],
    Geometry: ['calForm', 'Screen and posture', 'Measure the lit area. Positive X is right and positive Y is down. Use a separate target page only for another host. Open Target screen.html there in full screen. Enter its pixel dimensions below.'],
    Calibration: ['calForm', 'Sampling and smoothing', 'Paper defaults use one second to settle, 50 samples per target and a five-frame average.'],
    Gestures: ['imuForm', 'Tilt recognition', 'The acceleration filter runs at a nominal 100 Hz. Clicks also require roll and a return to neutral.'],
    Output: ['outForm', 'Pointer tuning', 'A saved output choice never arms the pointer. Calibrate and explicitly arm it each session.']
};

function form() {
    for (const [group, [dest, title, help]] of Object.entries(groups)) {
        const panel = document.createElement('article');
        panel.innerHTML = '<h2>' + title + '</h2><p>' + help + '</p><div class="fields"></div>';
        $(dest).append(panel);
        for (const [g, key, label, d, low, high, step, units] of config.fields) {
            if (g !== group) continue;
            const row = document.createElement('div');
            row.className = 'field';
            const l = document.createElement('label');
            l.textContent = label;
            l.htmlFor = 'setting-' + key;
            row.append(l);
            let el = document.createElement('input');
            if (typeof d === 'number') {
                el.type = 'number';
                el.min = low;
                el.max = high;
                el.step = step
            } else if (typeof d === 'boolean') {
                el.type = 'checkbox'
            } else if (Array.isArray(low)) {
                el = document.createElement('select');
                for (const item of low) el.add(new Option(({
                    orlosky: "Orlosky · JEOresearch",
                    pupil: "Pupil ellipse",
                    ring: "Glint ring",
                    onnx: "Iris · ONNX",
                    preview: "Preview only",
                    windows: "Windows",
                    absolute: "BLE absolute",
                    relative: "BLE relative",
                    off: "Off",
                    tilt: "Head tilt",
                    dwell: "Dwell"
                })[item], item))
            } else if (key === 'port') {
                const list = document.createElement('datalist');
                list.id = 'ports';
                for (const item of ['auto',...config.ports]) list.append(new Option(item, item));
                row.append(list);
                el.setAttribute('list', 'ports')
            }
            fields[key] = el;
            el.id = l.htmlFor;
            el.oninput = () => mark(true);
            row.append(el);
            if (units) {
                const u = document.createElement('span');
                u.textContent = units;
                row.append(u)
            }
            panel.lastChild.append(row)
        }
    }
    fill(config.cfg)
}
$('save').onclick = async () => {
    try {
        const cfg = values();
        await send('settings', {
            cfg
        });
        config.cfg = cfg;
        mark(false);
        history = [];
        toast('Settings applied. Pointer paused.')
    } catch (e) {
        toast(e.message)
    }
};
$('undo').onclick = () => {
    fill(config.cfg);
    mark(false)
};
$('reset').onclick = () => {
    fill(config.defaults);
    mark(true)
};

function download(name, content, type) {
    const url = URL.createObjectURL(new Blob([content], {
        type
    }));
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000)
}
$('export').onclick = () => download('eyegaze-profile.json', JSON.stringify(config.cfg, null, 2), 'application/json');
$('import').onclick = () => $('file').click();
$('file').onchange = async e => {
    try {
        const data = JSON.parse(await e.target.files[0].text());
        const newer = ['margin','offset','delay','maxError','jitter','swap'];
        if (!data || Object.keys(fields).some(k => !(k in data) && !newer.includes(k))) throw Error();
        fill({...config.defaults,...data});
        mark(true);
        toast('Review the loaded settings before applying.')
    } catch {
        toast('Cannot read profile. Select an exported EyeGaze JSON file.')
    }
    e.target.value = ''
};
$('download').onclick = () => download('eyegaze-' + state.mode + '-check.csv', 'target_u,target_v,pred_u,pred_v,error_px,initial_error_px\n' + state.results.map(r => r.join(',')).join('\n'), 'text/csv');
$('switch').onclick = () => {
    if (dirty) return toast('Apply or discard settings first.');
    action(state.mode === 'hardware' ? 'idle' : 'hardware')
};
$('stop').onclick = () => action('pause');
$('arm').onclick = () => dirty ? toast('Apply or discard settings first.') : action('arm');
$('reconnect').onclick = () => {
    if(dirty) return toast('Apply or discard settings first.');
    if(state.mode==='hardware' && confirm('Stop output, reset the IMU and clear this calibration?')) action('hardware')
};
function ports(items){
    $('ports').replaceChildren(...['auto',...items].map(item=>new Option(item,item)));
    set('portList',items.length?'Available ports · '+items.join('  ·  '):'No serial ports found. Check USB, then refresh ports.')
}
$('rescan').onclick=async()=>{
    try{const info=await (await fetch('/config')).json();ports(info.ports)}
    catch{toast('Port scan failed. Check the local server.')}
};
$('move').onclick = () => action('move');
$('pair').onclick = () => action('pair');
$('shutdown').onclick = async () => {
    if (!confirm('Stop all tracking and close the local server?')) return;
    ended = true;
    await action('shutdown');
    document.body.textContent = 'Session closed. You can close this tab.'
};
const colors = ['#098876', '#6976dc', '#d97931'];

function canvas(id, fn) {
    const c = $(id),
        w = c.clientWidth,
        h = c.clientHeight;
    if (!w || !h) return;
    const ratio = window.devicePixelRatio || 1;
    c.width = w * ratio;
    c.height = h * ratio;
    const ctx = c.getContext('2d');
    ctx.scale(ratio, ratio);
    fn(ctx, w, h)
}

function plot(id, field, span) {
    canvas(id, (x, w, h) => {
        x.lineWidth = 1;
        x.strokeStyle = '#e3ecee';
        for (let i = 0; i <= 4; i++) {
            x.beginPath();
            x.moveTo(0, 3 + i * (h - 6) / 4);
            x.lineTo(w, 3 + i * (h - 6) / 4);
            x.stroke()
        }
        colors.forEach((col, i) => {
            x.strokeStyle = col;
            x.lineWidth = 1.9;
            x.beginPath();
            history.forEach((d, j) => {
                if (!d[field]) return;
                const v = d[field][i];
                x.lineTo(w - (history.length - 1 - j) * w / 99, h / 2 - Math.max(-1, Math.min(1, v / span)) * (h / 2 - 5))
            });
            x.stroke()
        })
    })
}

function chart(id, s, layout = false) {
    canvas(id, (x, w, h) => {
        const scale = Math.min((w - 52) / s.size[0], (h - 47) / s.size[1]),
            W = s.size[0] * scale,
            H = s.size[1] * scale;
        const ox = (w - W) / 2,
            oy = (h - H) / 2 - 4;
        x.strokeStyle = '#4b6879';
        x.strokeRect(ox, oy, W, H);
        for (let i = 1; i < 4; i++) {
            x.beginPath();
            x.strokeStyle = '#203e50';
            x.moveTo(ox + W * i / 4, oy);
            x.lineTo(ox + W * i / 4, oy + H);
            x.moveTo(ox, oy + H * i / 4);
            x.lineTo(ox + W, oy + H * i / 4);
            x.stroke()
        }
        config.points.fit.forEach(([u, v], i) => {
            const X = ox + u * W,
                Y = oy + v * H;
            x.beginPath();
            x.arc(X, Y, layout ? 10 : 3.3, 0, 2 * Math.PI);
            x.fillStyle = layout ? '#b4f0db' : '#7b9cae';
            x.fill();
            if (layout) {
                x.fillStyle = '#112a38';
                x.font = '600 11px Segoe UI';
                x.textAlign = 'center';
                x.fillText(i + 1, X, Y + 3.5)
            }
        });
        if (layout) return;
        if (s.uv) {
            x.beginPath();
            x.arc(ox + s.uv[0] * W, oy + s.uv[1] * H, 8, 0, Math.PI * 2);
            x.fillStyle = '#5af5c0';
            x.fill();
            x.strokeStyle = '#6ee5c8';
            x.beginPath();
            x.arc(ox + s.uv[0] * W, oy + s.uv[1] * H, 15, 0, Math.PI * 2);
            x.stroke()
        }
    })
}

function marker(img, aim, xy) {
    const el = $(img),
        a = $(aim),
        w = el.clientWidth,
        h = el.clientHeight;
    a.hidden = !xy || !w;
    if (xy && w) {
        const scale = Math.min(w / 640, h / 480);
        a.style.left = (w / 2 + (xy[0] - .5) * 640 * scale) + 'px';
        a.style.top = (h / 2 + (xy[1] - .5) * 480 * scale) + 'px'
    }
}

function histogram() {
    const el = $('optic');
    if (!el.naturalWidth) return;
    canvas('hist', (x, w, h) => {
        const c = document.createElement('canvas');
        c.width = 160;
        c.height = 120;
        const ctx = c.getContext('2d');
        ctx.drawImage(el, 0, 0, 160, 120);
        const pix = ctx.getImageData(0, 0, 160, 120).data,
            counts = Array(64).fill(0);
        for (let i = 0; i < pix.length; i += 4) counts[Math.floor((pix[i] + pix[i + 1] + pix[i + 2]) / 12)]++;
        const max = Math.max(...counts);
        x.fillStyle = '#0b8d7d';
        counts.forEach((n, i) => x.fillRect(w * i / 64, h, w / 64 - 1, -n * h / max))
    })
}
$('optic').onload = histogram;
const phaseNames = {
    fit: 'Calibration',
    align: 'Seat alignment',
    check: 'Accuracy check'
};
async function closeStage() {
    stage = false;
    $('stage').hidden = true;
    if (document.fullscreenElement) await document.exitFullscreen().catch(() => {});
}
async function cancel() {
    if (!stage) return;
    await closeStage();
    await action('cancel')
}
$('cancel').onclick = cancel;
let displayedEpoch = -1;

function capture() {
    if (!stage || !config.cfg.remote || $('capture').hidden || document.hidden) return;
    $('capture').hidden = true;
    action('shown', {
        epoch: displayedEpoch
    })
}
$('capture').onclick = capture;
document.addEventListener('keydown', e => {
    if(e.code==='Escape'&&!stage&&state?.armed){ action('pause'); return }
    if (stage && config.cfg.remote && e.code === 'Space') {
        e.preventDefault();
        if (!e.repeat) capture()
    }
});
document.onfullscreenchange = () => {
    if (!document.fullscreenElement && stage) cancel()
};
document.onvisibilitychange = () => {
    if (stage && document.hidden) cancel()
};
all('[data-start]').forEach(b => b.onclick = async () => {
    if (dirty) return toast('Apply or discard the pending settings.');
    const overlay = $('stage');
    overlay.hidden = false;
    set('phase', 'Preparing targets');
    set('cue', '');
    $('target').hidden = true;
    $('capture').hidden = true;
    lastEpoch = -1;
    try {
        await overlay.requestFullscreen();
        await new Promise(resolve => setTimeout(resolve, 200));
        if (!document.fullscreenElement) throw Error('Allow full screen to calibrate.');
        const size = [innerWidth, innerHeight].map(x => Math.round(x * devicePixelRatio));
        await send(b.dataset.start, {
            size
        });
        stage = true
    } catch (e) {
        await closeStage();
        toast(e.message)
    }
});

function showStage(s) {
    if (!stage) return;
    if (!s.phase) {
        closeStage();
        go('calibration');
        toast(s.message);
        return
    }
    const [x, y] = s.target;
    const remote = config.cfg.remote;
    $('target').hidden = remote;
    $('target').style.left = x * (innerWidth - 1) + 'px';
    $('target').style.top = y * (innerHeight - 1) + 'px';
    $('hint').style.top = remote ? '35%' : (y > .56 ? '16%' : '68%');
    const number = ({
        fit: 0,
        align: 13,
        check: 16
    })[s.phase] + 1 + s.index;
    set('phase', remote ? 'Look at point ' + number + ' on the paired screen' : phaseNames[s.phase] + '   ' + (s.index + 1) + ' / ' + config.points[s.phase].length);
    set('cue', s.message + '   ·   ' + s.samples + ' / ' + s.goal + (s.resets ? '   ·   Resets ' + s.resets : ''));
    $('progress').value = s.samples / s.goal;
    if (s.epoch !== lastEpoch) {
        lastEpoch = s.epoch;
        if (remote) {
            displayedEpoch = s.epoch;
            $('capture').hidden = false
        } else requestAnimationFrame(() => requestAnimationFrame(() => {
            if (stage && document.fullscreenElement && !document.hidden) action('shown', {
                epoch: s.epoch
            })
        }))
    }
    if (remote && !$('capture').hidden) set('cue', 'Press Space when the wearer is looking at the point.');
}

function row(table, values) {
    const r = table.insertRow();
    for (const value of values) r.insertCell().textContent = value
}

function render(s) {
    const m = s.metrics,
        demo = s.mode === 'demo',
        live = s.mode === 'hardware';
    $('demo').hidden = demo;
    if (s.mode !== previousMode) {
        history = [];
        previousMode = s.mode
    }
    set('mode', demo ? 'Simulation' : live ? 'Hardware' : 'Disconnected');
    $('mode').classList.toggle('live', live);
    set('switch', live ? 'Disconnect' : 'Connect devices');
    set('notice', s.warning || (demo && s.reason ? s.reason : demo ? 'Simulation · A generated eye and simulated head turns drive the detector. Mouse output is disabled.' :
        s.locked ? s.message : live ? s.reason || s.status + '   ·   Eye feature detected' : s.status || 'Connect the hardware or start the simulation.'));
    $('notice').classList.toggle('alert', !!s.warning || s.locked || (!s.valid && !demo));
    set('sourceLabel', demo ? 'Synthetic' : live ? 'Camera ' + config.cfg.camera : 'Offline');
    set('optLabel', $('sourceLabel').textContent);
    set('camLink', demo ? 'Sample' : s.age != null && s.age < 250 ? 'Live' : 'Off');
    set('imuLink', demo ? 'Simulated' : m.angles ? 'Synced' : 'Waiting');
    set('bleLink', m.ble || 'offline');
    $('ledCam').classList.toggle('ok', live && s.age != null && s.age < 250);
    $('ledIMU').classList.toggle('ok', live && !!m.angles);
    $('ledBle').classList.toggle('ok', ['armed', 'ready'].includes(m.ble));
    set('transport', s.armed ? 'Output active · ' + config.cfg.route : 'Pointer off');
    set('score', fmt(m.score, 2));
    set('light', fmt(m.light, 0, ' / 255'));
    set('ms', fmt(m.ms, 1, ' ms'));
    set('fps', fmt(m.fps, 1, ' fps'));
    set('coords', m.xy ? 'X ' + Math.round(m.xy[0] * 640) + '   Y ' + Math.round(m.xy[1] * 480) : 'No feature');
    marker('eye', 'crosshair', m.xy);
    marker('optic', 'opticCross', m.xy);
    set('screenSize', s.size.join(' × ') + (s.trained ? '' : ' · reference'));
    set('mapCaption', s.uv ? (demo ? 'Simulated gaze' : 'Gaze estimate') : s.trained ? 'Signal outside range' : 'Calibration needed');
    set('sx', s.uv ? Math.round(s.uv[0] * (s.size[0] - 1)) + ' px' : '—');
    set('sy', s.uv ? Math.round(s.uv[1] * (s.size[1] - 1)) + ' px' : '—');
    set('statusText', s.armed ? 'Output active' : s.message);
    set('statusSub', demo ? 'Simulation only · Output locked' : s.armHint || 'Ready to arm · Confirm your receiver and click settings.');
    $('arm').disabled = dirty || !!s.armHint || !live || s.armed;
    $('stop').disabled = !s.armed;
    all('[data-start]').forEach(b => b.disabled = !s.valid || !!s.phase || s.armed || (b.dataset.start !== 'fit' && !s.trained));
    $('move').hidden = !demo;
    $('move').disabled = !s.trained;
    set('move', s.adjustment.some(Boolean) ? 'Return to original seat' : 'Simulate a seat change');
    ['yaw', 'pitch', 'roll'].forEach((id, i) => set(id, fmt(m.angles?.[i], 1, '°')));
    ['seatX', 'seatY', 'seatZ'].forEach((id, i) => set(id, fmt(s.seat[i], 0, ' mm')));
    set('seatSource', s.rms != null && s.passed ? 'Target estimate' : 'Configured / last accepted');
    if (page === 'overview') {
        chart('grid', s);
        plot('trend', 'angles', Math.max(6, ...history.flatMap(h => (h.angles || []).map(Math.abs))))
    }
    if (page === 'calibration') {
        chart('layout', s, true);
        const err = s.results.map(x => x[4]).sort((a, b) => a - b);
        set('med', fmt(err[2], 1, ' px'));
        set('worst', fmt(err[4], 1, ' px'));
        set('loss', fmt(s.loss, 6));
        set('verdict', s.passed ? 'Passed' : err.length ? 'Retry' : 'Pending');
        $('verdict').classList.toggle('pass', s.passed);
        $('errors').replaceChildren();
        config.points.check.forEach((_, i) => row($('errors'), [i + 1, fmt(s.results[i]?.[4], 1, ' px'), fmt(s.results[i]?.[5], 1, ' px')]));
        const diag=Math.hypot(...s.size),limit=Math.min(diag*.08,config.cfg.maxError || Infinity);
        const fixed=s.results.map(r=>r[5]).sort((a,b)=>a-b);
        set('capLabel','Worst limit · '+fmt(limit,1,' px'));
        set('resets',String(s.resets));set('rms',fmt(s.rms,1,' mm'));
        set('gain',err.length===5?fmt(fixed[2]-err[2],1,' px'):'—');
        set('explain',err.length ? s.passed ? 'Passed. Check that the worst error is small enough for your actual controls.' : 'Inspect the largest error. Recheck the corner view and display measurements.' : 'Complete a five-point check for measured errors.');
        set('checkMessage', s.message + ' · Median limit '+fmt(.04*diag,1,' px')+' · Worst limit '+fmt(limit,1,' px'));
        $('download').disabled = !err.length
    }
    if (page === 'optics'){
        set('algo',config.cfg.detector==='orlosky'||(demo&&config.cfg.detector==='onnx')?'Orlosky · JEOresearch':config.cfg.detector);
        set('age',fmt(s.age,0,' ms'));set('cost',fmt(m.ms,1,' ms'));set('cover',fmt(m.coverage,0,'%'));
        set('advice',demo ? 'Synthetic pattern. ONNX selection uses Orlosky in simulation.' :
           m.ms>150?'Slow detection. Choose a faster method before arming.' :
           m.light<45 && config.cfg.detector!=='ring'?'Dark scene. Check the lens and select Glint ring if you see distinct reflections.' :
           !m.xy?'Check focus and feature choice. Adjust the search inset if the corners are dark.' :
           m.score<config.cfg.confidence?'Score below threshold. Check the feature before lowering the score limit.':'Look to all four corners and confirm that the tracked feature stays consistent.');
    }
    if (page === 'motion') {
        set('portName',demo?'Simulated':m.port||'—'); set('hz',fmt(m.hz,1,' Hz')); set('invalid',fmt(m.malformed,0));
        set('imuAdvice',demo?'Connect the headset for live serial diagnostics.':m.sensorError || s.status || 'Waiting for connection');
        $('reconnect').disabled=!live||s.armed;
        set('baseline', (m.baseline || 0) + ' / 150 baseline samples');
        $('sensors').replaceChildren();
        for (const [name, key] of [
                ['Acceleration · g', 'acc'],
                ['Angular rate · °/s', 'gyro'],
                ['Gyro bias · °/s', 'bias'],
                ['Bandpass · g', 'band']
            ]) row($('sensors'), [name, ...[0, 1, 2].map(i => fmt(m[key]?.[i], 3))]);
        set('jerk', fmt(m.jerk, 2, ' m/s³'));
        set('resid', fmt(m.extra, 3, ' g'));
        set('gesture', m.gesture || '—');
        plot('band', 'band', Math.max(.06, ...history.flatMap(h => (h.band || []).map(Math.abs))))
    }
    if (page === 'output') {
        set('bleBadge', (m.profile || 'none') + ' / ' + (m.ble || 'offline'));
        set('bleHelp', m.profile === 'none' || !m.profile ? 'Connect the ESP32 with EyeGaze 5 firmware to begin pairing.' : 'Look for ' + (m.profile === 'relative' ? 'EyeGaze Mouse' : 'EyeGaze Point') + ' in Bluetooth settings.');
        $('pair').disabled = !live || s.armed || m.profile === 'none' || !m.profile || m.ble !== 'offline'
    }
    if (page === 'session') {
        $('log').replaceChildren();
        for (const [ts, msg] of s.events) {
            const el = document.createElement('div'),
                time = document.createElement('time');
            time.textContent = ts;
            el.append(time, msg);
            $('log').append(el)
        }
    }
}
async function poll() {
    try {
        const next = await (await fetch('/state')).json();
        if (ended) return;
        state = next;
        history.push(next.metrics);
        if (history.length > 100) history.shift();
        render(next);
        showStage(next);
        if (!stage && (page === 'overview' || page === 'optics') && !fetching) {
            const el = $(page === 'overview' ? 'eye' : 'optic');
            if (next.age == null || next.age > 250) {
                el.removeAttribute('src');
                const hist=$('hist');hist.getContext('2d').clearRect(0,0,hist.width,hist.height)
            }
            else {
                fetching = true;
                const done = () => {
                    fetching = false
                };
                el.onload = () => { done(); if(el.id==='optic')histogram() };
                el.onerror = done;
                el.src = '/frame?t=' + Date.now()
            }
        }
    } catch (e) {
        if (!ended) {
            set('notice', 'Local server unavailable. Restart the dashboard if needed.');
            $('arm').disabled=true;
            if(stage) closeStage();
            console.error(e)
        }
    }
    if (!ended) setTimeout(poll, stage ? 65 : 140)
}
async function init() {
    config = await (await fetch('/config')).json();
    form();
    ports(config.ports);
    const demo = document.createElement('button');
    demo.textContent = 'Simulation';
    demo.className = 'link';
    demo.onclick = () => {
        if (!dirty) action('demo');
        else toast('Apply or discard settings first.')
    };
    $('switch').before(demo);
    demo.id = 'demo';
    go('overview');
    poll()
}
window.addEventListener('pagehide', () => {
    if (!ended && config) fetch('/control', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-EyeGaze': config.token
        },
        body: JSON.stringify({
            action: 'pause'
        }),
        keepalive: true
    }).catch(() => {})
});
init().catch(e => toast(e.message));

