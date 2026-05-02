/* ═══════════════════════════════════════════════════
   DIOUBI CANNON v2.0 — Frontend Logic
   ═══════════════════════════════════════════════════ */

// ── State ────────────────────────────────────────────
let currentFilter = 'new';
let currentAppFilter = 'generated';
let selectedJobIds = new Set();
let currentEditAppId = null;
let searchTimeout = null;

// ── Theme Management ─────────────────────────────
function initTheme() {
    const savedTheme = localStorage.getItem('theme') || 'dark';
    document.documentElement.setAttribute('data-theme', savedTheme);
    updateThemeIcon(savedTheme);
}

function toggleTheme() {
    const currentTheme = document.documentElement.getAttribute('data-theme');
    const newTheme = currentTheme === 'dark' ? 'light' : 'dark';

    document.documentElement.setAttribute('data-theme', newTheme);
    localStorage.setItem('theme', newTheme);
    updateThemeIcon(newTheme);
}

function updateThemeIcon(theme) {
    const icon = document.getElementById('theme-toggle-icon');
    if (icon) {
        icon.textContent = theme === 'dark' ? '🌙' : '☀️';
    }
}

// Initialize theme immediately
initTheme();

// ── API Helper ───────────────────────────────────────
async function api(endpoint, options = {}) {
    const url = `/api${endpoint}`;
    const config = {
        headers: { 'Content-Type': 'application/json' },
        ...options,
    };
    if (config.body && typeof config.body === 'object') {
        config.body = JSON.stringify(config.body);
    }
    try {
        const res = await fetch(url, config);
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }
        return data;
    } catch (err) {
        toast(err.message, 'error');
        throw err;
    }
}

// ── Toast Notifications ──────────────────────────────
function toast(message, type = 'info') {
    const container = document.getElementById('toasts');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => el.remove(), 4000);
}

// ── Tab Switching ────────────────────────────────────
document.querySelectorAll('.tab').forEach(tab => {
    tab.addEventListener('click', () => {
        document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
        document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
        tab.classList.add('active');
        const panelId = `panel-${tab.dataset.tab}`;
        document.getElementById(panelId).classList.add('active');

        // Load data for the tab
        if (tab.dataset.tab === 'triage') loadJobs();
        if (tab.dataset.tab === 'review') loadApplications();
        if (tab.dataset.tab === 'cannon') refreshStats();
        if (tab.dataset.tab === 'analytics') loadAnalytics();
    });
});

// ── Stats ────────────────────────────────────────────
async function refreshStats() {
    try {
        const stats = await api('/stats');
        setText('stat-new', `${stats.jobs_new || 0} New`);
        setText('stat-approved', `${stats.jobs_approved || 0} Approved`);
        setText('stat-generated', `${stats.drafts_ready || 0} Ready`);
        setText('stat-sent', `${stats.sent_today || 0} Sent Today`);
    } catch (e) { /* silent */ }
}

function setText(id, text) {
    const el = document.getElementById(id);
    if (el) {
        const numSpan = el.querySelector('.stat-num');
        if (numSpan) {
            const parts = text.split(' ');
            numSpan.textContent = parts[0];
            el.childNodes[el.childNodes.length - 1].textContent = ' ' + parts.slice(1).join(' ');
        } else {
            el.textContent = text;
        }
    }
}

// ═══════════════════════════════════════════════════
// HARVEST
// ═══════════════════════════════════════════════════

async function harvest() {
    const btn = document.getElementById('btn-harvest');
    const progress = document.getElementById('harvest-progress');

    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Scraping...';
    progress.textContent = '⏳ Scanning ausbildung.de — this may take a minute...';

    try {
        const data = await api('/harvest', { method: 'POST' });
        progress.textContent = `✅ Found ${data.new_jobs} new jobs!`;
        toast(`Harvested ${data.new_jobs} new jobs`, 'success');
        refreshStats();
    } catch (e) {
        progress.textContent = '❌ Harvest failed. Check console.';
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span class="btn-icon">🔍</span> Start Harvest';
    }
}

async function enrichJobs() {
    toast('Enriching job descriptions...', 'info');
    try {
        const data = await api('/enrich', { method: 'POST' });
        toast(`Enriched ${data.enriched} jobs with full descriptions`, 'success');
    } catch (e) { /* toast already shown */ }
}

async function classifyAll() {
    toast('Auto-classifying jobs...', 'info');
    try {
        const data = await api('/classify', { method: 'POST' });
        toast(`Classified ${data.classified} jobs`, 'success');
        loadJobs();
    } catch (e) { /* toast already shown */ }
}

// ── Feature 4: Email Extraction ──────────────────────
async function extractEmails() {
    toast('Scanning job pages for recruiter emails...', 'info');
    try {
        const data = await api('/extract-emails', { method: 'POST' });
        toast(`📧 Found ${data.found} new email addresses`, 'success');
        loadJobs();
    } catch (e) { /* toast already shown */ }
}

// ── Feature 6: Duplicate Detection ───────────────────
async function showDuplicates() {
    const area = document.getElementById('duplicates-area');
    area.innerHTML = '<p style="color:var(--text-muted);">🔍 Scanning for duplicates...</p>';

    try {
        const dupes = await api('/duplicates');
        if (!dupes.length) {
            area.innerHTML = '<div class="card glass" style="margin-top:0.5rem;padding:1rem;"><p>✅ No duplicate companies found!</p></div>';
            return;
        }

        let html = '<div class="card glass" style="margin-top:0.5rem;padding:1rem;">';
        html += `<h3>⚠️ Found ${dupes.length} companies with multiple listings</h3>`;
        html += '<div style="margin-top:0.75rem;">';

        for (const group of dupes) {
            html += `<div class="dupe-group">`;
            html += `<div class="dupe-company">${esc(group.company)} <span class="dupe-count">(${group.count} listings)</span></div>`;
            for (const job of group.jobs) {
                const specLabel = getSpecLabel(job.specialty);
                html += `<div class="dupe-job">
                    <span class="specialty-tag ${job.specialty || 'none'}">${specLabel}</span>
                    <span>${esc(job.title)}</span>
                    <span class="dupe-status">${job.status}</span>
                    <button class="btn btn-sm btn-danger" onclick="event.stopPropagation(); quickAction(${job.id}, 'delete')">🗑️</button>
                </div>`;
            }
            html += `</div>`;
        }

        html += '</div></div>';
        area.innerHTML = html;
    } catch (e) {
        area.innerHTML = '<p style="color:var(--danger);">Failed to check duplicates</p>';
    }
}

// ── Feature 5: Scheduled Harvest ─────────────────────
async function toggleSchedule() {
    const btn = document.getElementById('btn-schedule');
    const status = document.getElementById('schedule-status');
    const interval = parseInt(document.getElementById('schedule-interval').value);

    try {
        // Check current status
        const current = await api('/schedule');

        if (current.enabled) {
            // Stop it
            await api('/schedule', { method: 'POST', body: { enabled: false } });
            btn.innerHTML = '▶️ Start Schedule';
            btn.classList.remove('btn-danger');
            btn.classList.add('btn-secondary');
            status.textContent = '⏸️ Scheduler stopped';
            toast('Scheduler stopped', 'info');
        } else {
            // Start it
            await api('/schedule', { method: 'POST', body: { enabled: true, interval_hours: interval } });
            btn.innerHTML = '⏹️ Stop Schedule';
            btn.classList.remove('btn-secondary');
            btn.classList.add('btn-danger');
            status.textContent = `✅ Auto-harvest every ${interval}h`;
            toast(`Scheduler started! Harvesting every ${interval} hours`, 'success');
        }
    } catch (e) { /* toast already shown */ }
}

async function checkScheduleStatus() {
    try {
        const data = await api('/schedule');
        const btn = document.getElementById('btn-schedule');
        const status = document.getElementById('schedule-status');
        if (data.enabled) {
            btn.innerHTML = '⏹️ Stop Schedule';
            btn.classList.remove('btn-secondary');
            btn.classList.add('btn-danger');
            status.textContent = `✅ Auto-harvest every ${data.interval_hours}h`;
        }
    } catch (e) { /* silent */ }
}

// ── Manual & Quick Entry ─────────────────────────────
async function addQuickLink(event) {
    event.preventDefault();
    const btn = document.getElementById('btn-quick-link');
    const input = document.getElementById('q-url');
    const url = input.value.trim();

    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>';

    try {
        await api('/jobs/quick-link', {
            method: 'POST',
            body: { url: url }
        });
        toast('✅ Job fetched and added to Triage', 'success');
        input.value = '';
        refreshStats();
    } catch (e) {
        /* toast already shown by api helper */
    } finally {
        btn.disabled = false;
        btn.innerHTML = '🚀 Fetch';
    }
}

async function addManual(event) {
    event.preventDefault();

    const body = {
        company: document.getElementById('m-company').value.trim(),
        title: document.getElementById('m-title').value.trim(),
        url: document.getElementById('m-url').value.trim(),
        location: document.getElementById('m-location').value.trim(),
        email: document.getElementById('m-email').value.trim(),
        specialty: document.getElementById('m-specialty').value,
        description: document.getElementById('m-desc').value.trim(),
    };

    try {
        await api('/jobs/manual', { method: 'POST', body });
        toast(`Added: ${body.company}`, 'success');
        document.getElementById('manual-form').reset();
        refreshStats();
    } catch (e) { /* toast already shown */ }
}

// ═══════════════════════════════════════════════════
// TRIAGE
// ═══════════════════════════════════════════════════

// ── Feature 3: Search ────────────────────────────────
function debounceSearch() {
    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(() => {
        const query = document.getElementById('search-input').value.trim();
        if (query.length >= 2) {
            searchJobs(query);
        } else if (query.length === 0) {
            loadJobs();
        }
    }, 300);
}

async function searchJobs(query) {
    const grid = document.getElementById('jobs-grid');
    try {
        const statusParam = currentFilter ? `&status=${currentFilter}` : '';
        const jobs = await api(`/jobs/search?q=${encodeURIComponent(query)}${statusParam}`);
        selectedJobIds.clear();

        if (!jobs.length) {
            grid.innerHTML = `
                <div class="empty-state" style="grid-column: 1/-1">
                    <div class="emoji">🔍</div>
                    <p>No jobs matching "${esc(query)}"</p>
                </div>`;
            return;
        }

        grid.innerHTML = jobs.map(job => renderJobCard(job)).join('');
    } catch (e) {
        // Fall back to regular load
        loadJobs();
    }
}

async function loadJobs() {
    const grid = document.getElementById('jobs-grid');
    const filterParam = currentFilter ? `?status=${currentFilter}` : '';

    try {
        const jobs = await api(`/jobs${filterParam}`);
        selectedJobIds.clear();

        if (!jobs.length) {
            grid.innerHTML = `
                <div class="empty-state" style="grid-column: 1/-1">
                    <div class="emoji">📭</div>
                    <p>No jobs found with this filter. Try harvesting or changing the filter.</p>
                </div>`;
            return;
        }

        grid.innerHTML = jobs.map(job => renderJobCard(job)).join('');
    } catch (e) {
        grid.innerHTML = '<div class="empty-state"><p>Failed to load jobs.</p></div>';
    }
}

function renderJobCard(job) {
    const specClass = job.specialty || 'none';
    const specLabel = getSpecLabel(job.specialty);
    const isSelected = selectedJobIds.has(job.id);
    const statusBadge = job.status === 'approved'
        ? '<span style="color:var(--success);font-size:0.7rem;">✅ approved</span>'
        : job.status === 'skipped'
            ? '<span style="color:var(--warning);font-size:0.7rem;">⏭️ skipped</span>'
            : job.status === 'generated'
                ? '<span style="color:var(--accent-light);font-size:0.7rem;">⚡ generated</span>'
                : '';

    const emailBadge = job.email
        ? `<span style="color:var(--success);font-size:0.6rem;" title="${esc(job.email)}">📧</span>`
        : '';

    return `
    <div class="job-card ${isSelected ? 'selected' : ''}" id="job-${job.id}">
        <div class="job-card-header">
            <input type="checkbox" class="job-card-checkbox"
                ${isSelected ? 'checked' : ''}
                onchange="toggleSelect(${job.id})"
                onclick="event.stopPropagation()">
            <div class="job-card-info">
                <div class="job-card-company">${esc(job.company)}</div>
                <div class="job-card-title">${esc(job.title)}</div>
            </div>
        </div>
        <div class="job-card-meta">
            <span class="specialty-tag ${specClass}">${specLabel}</span>
            ${job.location ? `<span class="location-tag">📍 ${esc(job.location)}</span>` : ''}
            <span class="source-tag">${esc(job.source)}</span>
            ${statusBadge}
            ${emailBadge}
        </div>
        <div style="margin-top:0.5rem;">
            <select class="inline-specialty" onchange="changeSpecialty(${job.id}, this.value)" onclick="event.stopPropagation()">
                <option value="" ${!job.specialty ? 'selected' : ''}>—</option>
                <option value="fisi" ${job.specialty === 'fisi' ? 'selected' : ''}>FiSi</option>
                <option value="fiae" ${job.specialty === 'fiae' ? 'selected' : ''}>FiAe</option>
                <option value="fidp" ${job.specialty === 'fidp' ? 'selected' : ''}>FiDP</option>
                <option value="kfdm" ${job.specialty === 'kfdm' ? 'selected' : ''}>KfDM</option>
            </select>
        </div>
        <div class="job-card-actions">
            <button class="btn btn-sm btn-approve" onclick="event.stopPropagation(); quickAction(${job.id}, 'approve')">✅</button>
            <button class="btn btn-sm btn-skip" onclick="event.stopPropagation(); quickAction(${job.id}, 'skip')">⏭️</button>
            <button class="btn btn-sm btn-danger" onclick="event.stopPropagation(); quickAction(${job.id}, 'delete')">🗑️</button>
            ${job.url ? `<button class="btn btn-sm btn-outline" onclick="event.stopPropagation(); window.open('${esc(job.url)}','_blank')">🔗</button>` : ''}
        </div>
    </div>`;
}

function getSpecLabel(code) {
    const labels = {
        fisi: 'FiSi', fiae: 'FiAe', fidp: 'FiDP', kfdm: 'KfDM',
    };
    return labels[code] || '???';
}

function esc(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

// ── Selection ────────────────────────────────────────
function toggleSelect(jobId) {
    if (selectedJobIds.has(jobId)) {
        selectedJobIds.delete(jobId);
        document.getElementById(`job-${jobId}`)?.classList.remove('selected');
    } else {
        selectedJobIds.add(jobId);
        document.getElementById(`job-${jobId}`)?.classList.add('selected');
    }
}

function toggleSelectAll() {
    const checkboxes = document.querySelectorAll('.job-card-checkbox');
    const allSelected = selectedJobIds.size === checkboxes.length && checkboxes.length > 0;

    checkboxes.forEach(cb => {
        const card = cb.closest('.job-card');
        const jobId = parseInt(card.id.replace('job-', ''));

        if (allSelected) {
            selectedJobIds.delete(jobId);
            card.classList.remove('selected');
            cb.checked = false;
        } else {
            selectedJobIds.add(jobId);
            card.classList.add('selected');
            cb.checked = true;
        }
    });
}

// ── Quick Actions ────────────────────────────────────
async function quickAction(jobId, action) {
    try {
        if (action === 'delete') {
            await api('/jobs/bulk', {
                method: 'POST',
                body: { job_ids: [jobId], action: 'delete' },
            });
            toast('🗑️ Deleted', 'success');
        } else {
            await api(`/jobs/${jobId}`, {
                method: 'PATCH',
                body: { status: action === 'approve' ? 'approved' : 'skipped' },
            });
            toast(`${action === 'approve' ? '✅ Approved' : '⏭️ Skipped'}`, 'success');
        }
        loadJobs();
        refreshStats();
    } catch (e) { /* toast already shown */ }
}

async function changeSpecialty(jobId, specialty) {
    try {
        await api(`/jobs/${jobId}`, {
            method: 'PATCH',
            body: { specialty },
        });
    } catch (e) { /* toast already shown */ }
}

async function bulkAction(action) {
    if (selectedJobIds.size === 0) {
        toast('No jobs selected', 'info');
        return;
    }

    try {
        await api('/jobs/bulk', {
            method: 'POST',
            body: {
                job_ids: Array.from(selectedJobIds),
                action: action,
            },
        });
        const count = selectedJobIds.size;
        let icon = action === 'approve' ? '✅' : (action === 'skip' ? '⏭️' : '🗑️');
        toast(`${icon} ${count} jobs ${action}d`, 'success');
        selectedJobIds.clear();
        loadJobs();
        refreshStats();
    } catch (e) { /* toast already shown */ }
}

// ── Filter ───────────────────────────────────────────
function filterJobs(status) {
    currentFilter = status;
    document.querySelectorAll('[data-filter]').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.filter === (status || 'all'));
    });
    // Clear search when changing filter
    document.getElementById('search-input').value = '';
    loadJobs();
}

// ═══════════════════════════════════════════════════
// CANNON (Pipeline)
// ═══════════════════════════════════════════════════

async function runGenerate() {
    const progress = document.getElementById('generate-progress');
    progress.innerHTML = '⏳ Generating cover letters & emails...';

    try {
        const data = await api('/generate', { method: 'POST' });
        const success = data.results.filter(r => r.success).length;
        const failed = data.results.filter(r => !r.success).length;
        progress.innerHTML = `✅ ${success} generated, ${failed} failed`;
        document.getElementById('step-generate').classList.add('done');
        toast(`Generated ${success} applications`, 'success');
        refreshStats();
    } catch (e) {
        progress.innerHTML = '❌ Generation failed';
    }
}

async function runBuildPdfs() {
    const progress = document.getElementById('pdf-progress');
    progress.innerHTML = '⏳ Building PDFs (Anschreiben + CV + Anlagen)...';

    try {
        const data = await api('/build-pdfs', { method: 'POST' });
        if (data.results) {
            const success = data.results.filter(r => r.success).length;
            progress.innerHTML = `✅ ${success} PDFs built`;
            document.getElementById('step-pdf').classList.add('done');
            toast(`Built ${success} PDFs`, 'success');
        } else {
            progress.innerHTML = `✅ ${data.built || 0} PDFs (none needed)`;
        }
    } catch (e) {
        progress.innerHTML = '❌ PDF build failed';
    }
}

async function runCreateDrafts() {
    const progress = document.getElementById('draft-progress');
    progress.innerHTML = '⏳ Creating Gmail drafts...';

    try {
        const data = await api('/create-drafts', { method: 'POST' });
        if (data.results) {
            const success = data.results.filter(r => r.success).length;
            progress.innerHTML = `✅ ${success} drafts created`;
            document.getElementById('step-draft').classList.add('done');
            toast(`Created ${success} Gmail drafts`, 'success');
        } else {
            progress.innerHTML = `✅ ${data.created || 0} drafts (none needed)`;
        }
    } catch (e) {
        progress.innerHTML = '❌ Draft creation failed';
    }
}

async function confirmAndSend() {
    const apps = await api('/applications?status=generated');
    const ready = Array.isArray(apps) ? apps.filter(a => a.gmail_draft_id).length : 0;

    if (ready === 0) {
        toast('No drafts ready to send. Build PDFs and create drafts first.', 'info');
        return;
    }

    const confirmed = confirm(
        `🔥 FIRE CONFIRMATION\n\n` +
        `You are about to SEND ${ready} applications.\n\n` +
        `This will:\n` +
        `• Send ${ready} emails from your Gmail\n` +
        `• Log all entries to your Google Sheet\n\n` +
        `Are you sure?`
    );

    if (!confirmed) return;

    const progress = document.getElementById('send-progress');
    progress.innerHTML = '🔥 FIRING...';

    try {
        const data = await api('/send', { method: 'POST' });
        const success = data.results ? data.results.filter(r => r.success).length : 0;
        progress.innerHTML = `✅ ${success} applications SENT!`;
        document.getElementById('step-send').classList.add('done');
        toast(`🔥 ${success} applications sent!`, 'success');
        refreshStats();
    } catch (e) {
        progress.innerHTML = '❌ Send failed';
    }
}

// ═══════════════════════════════════════════════════
// REVIEW
// ═══════════════════════════════════════════════════

async function loadApplications() {
    const list = document.getElementById('apps-list');
    const filterParam = currentAppFilter ? `?status=${currentAppFilter}` : '';

    try {
        const apps = await api(`/applications${filterParam}`);

        if (!apps.length) {
            list.innerHTML = `
                <div class="empty-state">
                    <div class="emoji">📝</div>
                    <p>No applications found. Generate some from the Cannon tab.</p>
                </div>`;
            return;
        }

        list.innerHTML = apps.map(app => renderAppRow(app)).join('');
    } catch (e) {
        list.innerHTML = '<div class="empty-state"><p>Failed to load applications.</p></div>';
    }
}

function renderAppRow(app) {
    const specClass = app.specialty || 'none';
    const date = app.created_at ? new Date(app.created_at).toLocaleDateString('de-DE') : '';
    const sendBtn = app.status === 'generated'
        ? `<button class="btn btn-sm btn-approve" onclick="event.stopPropagation(); sendSingleApp(${app.id}, '${esc(app.company)}')" title="Send this application">📤 Send</button>`
        : '';

    // Email badge or info
    const emailInfo = app.job_email
        ? `<span class="app-email" title="${esc(app.job_email)}">📧 ${esc(app.job_email)}</span>`
        : `<span class="app-email missing" title="No recruiter email found! Click to add.">⚠️ No Email</span>`;

    return `
    <div class="app-row" onclick="openModal(${app.id})">
        <span class="specialty-tag ${specClass}">${getSpecLabel(app.specialty)}</span>
        <div>
            <div class="app-company">${esc(app.company)}</div>
            <div class="app-title">${esc(app.title)}</div>
        </div>
        ${emailInfo}
        <span class="app-status ${app.status}">${app.status}</span>
        <span class="app-date">${date}</span>
        ${sendBtn}
        <button class="btn btn-sm btn-outline" onclick="event.stopPropagation(); openModal(${app.id})">📄 View</button>
    </div>`;
}

function filterApps(status) {
    currentAppFilter = status;
    document.querySelectorAll('[data-filter-app]').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.filterApp === (status || 'all'));
    });
    loadApplications();
}

// ── Modal ────────────────────────────────────────────
async function openModal(appId) {
    currentEditAppId = appId;
    try {
        const app = await api(`/applications/${appId}`);
        document.getElementById('modal-title').textContent =
            `${app.company} — ${getSpecLabel(app.specialty)}`;
        document.getElementById('edit-cover').value = app.cover_letter || '';
        document.getElementById('edit-subject').value = app.email_subject || '';
        document.getElementById('edit-email').value = app.email_body || '';
        document.getElementById('edit-job-email').value = app.job_email || '';

        document.getElementById('modal-overlay').classList.add('open');
    } catch (e) { /* toast already shown */ }
}

function closeModal() {
    document.getElementById('modal-overlay').classList.remove('open');
    currentEditAppId = null;
}

function switchModalTab(tab) {
    document.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.modal-content').forEach(c => c.classList.add('hidden'));

    if (tab === 'cover') {
        document.querySelector('.modal-tab:nth-child(1)').classList.add('active');
        document.getElementById('modal-tab-cover').classList.remove('hidden');
    } else {
        document.querySelector('.modal-tab:nth-child(2)').classList.add('active');
        document.getElementById('modal-tab-email').classList.remove('hidden');
    }
}

async function saveApplication() {
    if (!currentEditAppId) return;

    const body = {
        cover_letter: document.getElementById('edit-cover').value,
        email_subject: document.getElementById('edit-subject').value,
        email_body: document.getElementById('edit-email').value,
        job_email: document.getElementById('edit-job-email').value,
    };

    try {
        await api(`/applications/${currentEditAppId}`, {
            method: 'PATCH',
            body,
        });
        toast('💾 Application saved', 'success');
        loadApplications();
    } catch (e) { /* toast already shown */ }
}

// ── Feature 1: Regenerate ────────────────────────────
async function regenerateApp() {
    if (!currentEditAppId) return;

    const btn = document.getElementById('btn-regenerate');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Regenerating...';

    try {
        const data = await api(`/applications/${currentEditAppId}/regenerate`, {
            method: 'POST',
        });
        toast('🔁 Cover letter & email regenerated!', 'success');

        // The old app was deleted and a new one created — switch to the new ID
        if (data.new_app && data.new_app.id) {
            currentEditAppId = data.new_app.id;
            // Update modal with new data directly
            document.getElementById('modal-title').textContent =
                `${data.new_app.company} — ${getSpecLabel(data.new_app.specialty)}`;
            document.getElementById('edit-cover').value = data.new_app.cover_letter || '';
            document.getElementById('edit-subject').value = data.new_app.email_subject || '';
            document.getElementById('edit-email').value = data.new_app.email_body || '';
        } else {
            // Fallback: try to reload with whatever ID we have
            await openModal(currentEditAppId);
        }
        loadApplications();
    } catch (e) {
        /* toast already shown */
    } finally {
        btn.disabled = false;
        btn.innerHTML = '🔁 Regenerate';
    }
}

// ── Send Single Application ─────────────────────────
async function sendSingleApp(appId, companyName) {
    const confirmed = confirm(
        `📤 Send application to ${companyName}?\n\n` +
        `This will build the PDF, create a Gmail draft, and send it immediately.`
    );
    if (!confirmed) return;

    toast('📤 Sending application...', 'info');

    try {
        const data = await api(`/applications/${appId}/send`, {
            method: 'POST',
        });
        toast(`✅ ${data.message}`, 'success');
        loadApplications();
        refreshStats();
        // If modal is open for this app, close it
        if (currentEditAppId === appId) {
            closeModal();
        }
    } catch (e) {
        /* toast already shown */
    }
}

// ── Send from Modal ────────────────────────────────
async function sendFromModal() {
    if (!currentEditAppId) return;
    // Get company name from modal title
    const title = document.getElementById('modal-title').textContent;
    const company = title.split(' — ')[0] || 'this company';
    await sendSingleApp(currentEditAppId, company);
}

// ═══════════════════════════════════════════════════
// ANALYTICS (Feature 2)
// ═══════════════════════════════════════════════════

async function loadAnalytics() {
    try {
        const data = await api('/analytics');

        // Update funnel
        document.getElementById('funnel-scraped').textContent = data.total_scraped || 0;
        document.getElementById('funnel-approved').textContent = data.total_approved || 0;
        document.getElementById('funnel-generated').textContent = data.total_generated || 0;
        document.getElementById('funnel-sent').textContent = data.all_time_sent || 0;

        // Render daily chart
        renderBarChart('chart-daily', data.sent_per_day, 'day', 'count', 'var(--accent)');

        // Render specialty chart
        renderSpecialtyChart('chart-specialty', data.by_specialty);

    } catch (e) { /* toast already shown */ }
}

function renderBarChart(containerId, data, labelKey, valueKey, color) {
    const container = document.getElementById(containerId);
    if (!data || !data.length) {
        container.innerHTML = '<div class="empty-state" style="padding:2rem;"><p>No data yet. Send some applications!</p></div>';
        return;
    }

    const maxVal = Math.max(...data.map(d => d[valueKey]));

    let html = '<div class="bar-chart">';
    for (const item of data) {
        const pct = maxVal > 0 ? (item[valueKey] / maxVal) * 100 : 0;
        const label = item[labelKey] ? item[labelKey].split('-').pop() : '?';
        html += `
        <div class="bar-col">
            <div class="bar-value">${item[valueKey]}</div>
            <div class="bar-fill" style="height: ${Math.max(pct, 5)}%; background: ${color};"></div>
            <div class="bar-label">${label}</div>
        </div>`;
    }
    html += '</div>';
    container.innerHTML = html;
}

function renderSpecialtyChart(containerId, data) {
    const container = document.getElementById(containerId);
    if (!data || !data.length) {
        container.innerHTML = '<div class="empty-state" style="padding:2rem;"><p>No applications generated yet.</p></div>';
        return;
    }

    const total = data.reduce((sum, d) => sum + d.count, 0);
    const colors = {
        fisi: 'var(--fisi-color)',
        fiae: 'var(--fiae-color)',
        fidp: 'var(--fidp-color)',
        kfdm: 'var(--kfdm-color)',
        unknown: 'var(--text-muted)',
    };

    let html = '<div class="specialty-chart">';

    // Progress bars
    for (const item of data) {
        const pct = total > 0 ? ((item.count / total) * 100).toFixed(1) : 0;
        const color = colors[item.specialty] || 'var(--text-muted)';
        const label = getSpecLabel(item.specialty);
        html += `
        <div class="spec-bar-row">
            <span class="spec-bar-label">${label}</span>
            <div class="spec-bar-track">
                <div class="spec-bar-fill" style="width: ${pct}%; background: ${color};"></div>
            </div>
            <span class="spec-bar-count">${item.count} (${pct}%)</span>
        </div>`;
    }

    html += '</div>';
    container.innerHTML = html;
}

// ── Keyboard Shortcuts ───────────────────────────────
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
});

// ── Init ─────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    refreshStats();
    checkScheduleStatus();
    initTheme();
});
