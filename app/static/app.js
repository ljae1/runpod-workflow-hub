const $ = (id) => document.getElementById(id);
let packs = [];
let activeJob = null;
let pollTimer = null;
let selectedPack = null;
let services = {};
let baseReady = false;
let installBusy = false;
let busyJob = null;
let currentGpu = null;

function proxyUrl(port) {
  const { protocol, hostname } = window.location;
  const m = hostname.match(/^(.*)-\d+\.proxy\.runpod\.net$/);
  if (m) return `${protocol}//${m[1]}-${port}.proxy.runpod.net`;
  return `${protocol}//${hostname}:${port}`;
}

function fmtBytes(n) {
  if (!n) return '—';
  const units = ['B','KB','MB','GB','TB'];
  let i = 0, value = n;
  while (value >= 1024 && i < units.length - 1) { value /= 1024; i++; }
  return `${value.toFixed(i >= 3 ? 2 : 1)} ${units[i]}`;
}
function fmtSpeed(n) { return n ? `${fmtBytes(n)}/s` : '—'; }

function escapeHtml(value='') {
  return String(value).replace(/[&<>'"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch]));
}

async function api(path, opts={}) {
  const res = await fetch(path, {headers:{'Content-Type':'application/json'}, ...opts});
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(detail);
  }
  return res.json();
}

function renderServices(data={}) {
  services = data;
  const base = data.base || {};
  const items = [
    [base.ready ? 'System' : (base.status || 'Starting'), !!base.ready],
    ['ComfyUI', !!data.comfyui?.running],
    ['Jupyter', !!data.jupyter?.running],
  ];
  $('servicePills').innerHTML = items.map(([name,on]) => `<span class="pill ${on?'on':'pending'}">${escapeHtml(name)}</span>`).join('');
  $('openComfy').disabled = !data.comfyui?.running;
  $('openJupyter').disabled = !data.jupyter?.running;
  $('customLoraBtn').disabled = !base.ready || installBusy;
}

function renderGpuSummary() {
  if (!currentGpu) {
    $('gpuSummary').textContent = 'GPU: not detected';
    return;
  }
  $('gpuSummary').textContent = `Current GPU: ${currentGpu.name} · ${currentGpu.vram_gb} GB VRAM`;
}

function setupFailed() {
  const s = (services.base?.status || '').toLowerCase();
  return s.startsWith('setup failed');
}

function statusText(w) {
  if (!baseReady) return setupFailed() ? 'FAILED' : 'STARTING';
  if (installBusy && busyJob?.pack_id === w.id) return 'INSTALLING';
  if (w.state === 'installed') return 'INSTALLED';
  if (w.state === 'partial') return 'REPAIR';
  return w.badge || 'READY';
}

function gpuFit(w) {
  const cfg = w.gpu || {};
  if (!currentGpu || !cfg.suggested_min_vram_gb) return {cls:'neutral', text:'Current GPU fit: unknown'};
  const have = Number(currentGpu.vram_gb || 0);
  const min = Number(cfg.suggested_min_vram_gb || 0);
  const rec = Number(cfg.recommended_vram_gb || min);
  if (have >= rec) return {cls:'good', text:`Current GPU: ${have} GB · recommended`};
  if (have >= min) return {cls:'caution', text:`Current GPU: ${have} GB · meets minimum`};
  return {cls:'bad', text:`Current GPU: ${have} GB · below ${min} GB minimum`};
}

function gpuHtml(w) {
  const cfg = w.gpu || {};
  if (!Object.keys(cfg).length) return '';
  const fit = gpuFit(w);
  const rec = (cfg.recommended || []).join(' · ');
  const alt = (cfg.alternatives || []).join(' · ');
  const min = cfg.suggested_min_vram_gb ? `${cfg.suggested_min_vram_gb} GB min` : '';
  const ideal = cfg.recommended_vram_gb ? `${cfg.recommended_vram_gb} GB recommended` : '';
  return `<div class="gpu-block">
    <div class="gpu-head"><span>GPU</span><strong>${escapeHtml([min, ideal].filter(Boolean).join(' · '))}</strong></div>
    ${rec ? `<div class="gpu-picks"><b>Recommended:</b> ${escapeHtml(rec)}</div>` : ''}
    ${alt ? `<div class="gpu-alts"><b>Also viable:</b> ${escapeHtml(alt)}</div>` : ''}
    <div class="gpu-fit ${fit.cls}">${escapeHtml(fit.text)}</div>
  </div>`;
}

function renderPacks() {
  $('packCount').textContent = `${packs.length} available`;
  const note = $('installLockNote');
  if (installBusy) {
    const name = packs.find(p => p.id === busyJob?.pack_id)?.name || (busyJob?.pack_id === 'custom-lora' ? 'LoRA Downloader' : 'another install');
    note.textContent = `${name} is active. Other installers are locked until it finishes or is cancelled.`;
    note.classList.add('busy');
  } else {
    note.textContent = 'Only one setup or LoRA download can run at a time.';
    note.classList.remove('busy');
  }

  $('packGrid').innerHTML = packs.map((w, i) => {
    const locked = installBusy;
    const disabled = (!baseReady || locked) ? 'disabled' : '';
    let label;
    if (!baseReady) label = setupFailed() ? 'Setup failed' : 'Starting';
    else if (installBusy && busyJob?.pack_id === w.id) label = 'Installing…';
    else if (installBusy) label = 'Locked';
    else label = w.state==='installed' ? 'Verify / repair' : (w.state==='partial' ? 'Repair' : 'Install');
    const badgeClass = (!baseReady ? 'starting' : ((installBusy && busyJob?.pack_id===w.id) ? 'installing' : w.state));
    return `
    <article class="workflow-card ${selectedPack===w.id?'selected':''}" data-id="${escapeHtml(w.id)}">
      <span class="card-number">${String(i+1).padStart(2,'0')}</span>
      <span class="status-badge ${badgeClass}">${escapeHtml(statusText(w))}</span>
      <div class="card-body">
        <h3>${escapeHtml(w.name)}</h3>
        <p>${escapeHtml(w.description)}</p>
        ${gpuHtml(w)}
      </div>
      <div class="card-foot">
        <span class="size">Approx. ${w.estimated_gb ?? '?'} GB</span>
        <button class="button ${w.state==='installed'?'secondary':'primary'} install-btn" data-id="${escapeHtml(w.id)}" ${disabled}>${label}</button>
      </div>
    </article>`;
  }).join('');
  document.querySelectorAll('.workflow-card').forEach(card => card.addEventListener('click', () => {
    selectedPack = card.dataset.id; renderPacks();
  }));
  document.querySelectorAll('.install-btn').forEach(btn => btn.addEventListener('click', (e) => {
    e.stopPropagation(); if (!btn.disabled) startInstall(btn.dataset.id);
  }));
}

async function loadCatalog() {
  try {
    const data = await api('/api/packs');
    packs = data.packs || [];
    baseReady = !!data.base_ready;
    currentGpu = data.gpu || null;
    installBusy = !!data.install_busy;
    busyJob = data.active_job || null;
    renderGpuSummary();
    renderServices(data.services || {});
    renderPacks();
    if (busyJob && !activeJob) {
      activeJob = busyJob.id;
      showJob(busyJob);
      pollJob();
    }
  } catch (_) {
    baseReady = false;
    $('servicePills').innerHTML = '<span class="pill pending">Starting</span>';
    $('packCount').textContent = 'Starting';
    $('packGrid').innerHTML = '<div class="startup-card">Starting…</div>';
    $('gpuSummary').textContent = 'GPU: waiting for Hub';
    $('openComfy').disabled = true;
    $('openJupyter').disabled = true;
    $('customLoraBtn').disabled = true;
  }
}

function showJob(job, titleOverride=null) {
  $('progressPanel').classList.remove('hidden');
  $('progressPhase').textContent = (job.phase || job.status || 'Working').toUpperCase();
  const pack = packs.find(w => w.id === job.pack_id);
  $('progressTitle').textContent = titleOverride || pack?.name || (job.pack_id === 'custom-lora' ? 'LoRA Download' : job.pack_id);
  $('percent').textContent = `${Math.round(job.percent || 0)}%`;
  $('barFill').style.width = `${Math.max(0, Math.min(100, job.percent || 0))}%`;
  $('currentItem').textContent = job.item || 'Preparing…';
  $('jobMessage').textContent = job.message || '';
  const filePart = job.bytes_total ? `${fmtBytes(job.bytes_done)} / ${fmtBytes(job.bytes_total)}` : '';
  const stepPart = job.step_count ? `Step ${job.step_index} of ${job.step_count}` : '';
  $('rightMeta').textContent = [filePart, fmtSpeed(job.speed_bps), stepPart].filter(Boolean).join(' · ');
  $('logs').textContent = (job.logs || []).join('\n');
  $('logs').scrollTop = $('logs').scrollHeight;
  const warnings = job.optional_missing || [];
  if (warnings.length) {
    $('warningBox').classList.remove('hidden');
    $('warningBox').innerHTML = warnings.map(x=>`• ${escapeHtml(x)}`).join('<br>');
  } else $('warningBox').classList.add('hidden');
  $('cancelBtn').classList.toggle('hidden', !['queued','waiting','running'].includes(job.status));
}

async function startInstall(id) {
  try {
    const job = await api(`/api/install/${encodeURIComponent(id)}`, {method:'POST'});
    activeJob = job.id;
    installBusy = true;
    busyJob = job;
    renderServices(services);
    renderPacks();
    showJob(job);
    pollJob();
  } catch (err) { alert(err.message); await loadCatalog(); }
}

async function pollJob() {
  clearTimeout(pollTimer);
  if (!activeJob) return;
  try {
    const job = await api(`/api/jobs/${activeJob}`);
    busyJob = job;
    installBusy = ['queued','waiting','running'].includes(job.status);
    renderServices(services);
    renderPacks();
    showJob(job);
    if (['completed','failed','cancelled'].includes(job.status)) {
      activeJob = null;
      installBusy = false;
      busyJob = null;
      await loadCatalog();
      return;
    }
  } catch (err) {
    $('jobMessage').textContent = err.message;
  }
  pollTimer = setTimeout(pollJob, 650);
}

$('openComfy').addEventListener('click', () => { if (services.comfyui?.running) window.open(proxyUrl(8188), '_blank'); });
$('openJupyter').addEventListener('click', () => { if (services.jupyter?.running) window.open(proxyUrl(8888), '_blank'); });
$('refreshBtn').addEventListener('click', loadCatalog);
$('customLoraBtn').addEventListener('click', () => { if (baseReady && !installBusy) $('loraDialog').showModal(); });
$('closeDialog').addEventListener('click', () => $('loraDialog').close());
$('logsBtn').addEventListener('click', () => {
  $('logs').classList.toggle('hidden');
  $('logsBtn').textContent = $('logs').classList.contains('hidden') ? 'Logs' : 'Hide logs';
});
$('cancelBtn').addEventListener('click', async () => {
  if (!activeJob) return;
  await api(`/api/jobs/${activeJob}/cancel`, {method:'POST'});
});
$('loraForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (installBusy) { alert('Another install is already active.'); return; }
  const body = {
    repo_id: $('repoId').value.trim(),
    filename: $('filename').value.trim() || null,
    revision: $('revision').value.trim() || 'main',
    repo_type: $('repoType').value,
  };
  try {
    const job = await api('/api/custom-lora', {method:'POST', body:JSON.stringify(body)});
    $('loraDialog').close();
    activeJob = job.id;
    installBusy = true;
    busyJob = job;
    renderServices(services);
    renderPacks();
    showJob(job, 'LoRA Download');
    pollJob();
  } catch (err) { alert(err.message); await loadCatalog(); }
});

loadCatalog();
setInterval(() => { if (!activeJob) loadCatalog(); }, 4000);
