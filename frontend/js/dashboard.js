// Dashboard renderer - 4-category framework, sidebar nav, blue brand
(function() {
  'use strict';

  const CATEGORY_META = {
    keywords: {
      label: 'Keywords',
      description: 'Skills detected and section keyword density.',
      color: '#0d9488',
      colorBg: '#ccfbf1',
    },
    formatting: {
      label: 'Formatting',
      description: 'File parseability, structure, and date consistency.',
      color: '#d97706',
      colorBg: '#fef3c7',
    },
    structure: {
      label: 'Structure',
      description: 'Contact info, standard sections, education detail.',
      color: '#64748b',
      colorBg: '#f1f5f9',
    },
    content_quality: {
      label: 'Content Quality',
      description: 'Action verbs, quantification, length, and style.',
      color: '#e11d48',
      colorBg: '#ffe4e6',
    },
  };

  const CHECK_LABELS = {
    skills_detail: 'Skills Detail',
    formatting: 'File Formatting',
    date_format: 'Date Format',
    contact_info: 'Contact Information',
    sections: 'Standard Sections',
    education_detail: 'Education Detail',
    action_verbs: 'Action Verbs',
    quantification: 'Quantification',
    length: 'Resume Length',
    professional_email: 'Professional Email',
    buzzwords: 'Buzzwords',
  };

  const SEVERITY_LABELS = {
    critical: 'Critical',
    important: 'Important',
    minor: 'Minor',
  };

  // ── Bookmark state ──────────────────────────────────────────────────
  const bookmarkState = {
    isLoggedIn: false,
    savedMap: new Map(), // job url → bookmark id
  };

  const STAR_FILLED = `<svg class="w-4 h-4" fill="currentColor" viewBox="0 0 24 24"><path d="M11.48 3.499a.562.562 0 0 1 1.04 0l2.125 5.111a.563.563 0 0 0 .475.345l5.518.442c.499.04.701.663.321.988l-4.204 3.602a.563.563 0 0 0-.182.557l1.285 5.385a.562.562 0 0 1-.84.61l-4.725-2.885a.562.562 0 0 0-.586 0L6.982 20.54a.562.562 0 0 1-.84-.61l1.285-5.386a.562.562 0 0 0-.182-.557l-4.204-3.601a.562.562 0 0 1 .321-.988l5.518-.442a.563.563 0 0 0 .475-.345L11.48 3.5Z"/></svg>`;
  const STAR_OUTLINE = `<svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M11.48 3.499a.562.562 0 0 1 1.04 0l2.125 5.111a.563.563 0 0 0 .475.345l5.518.442c.499.04.701.663.321.988l-4.204 3.602a.563.563 0 0 0-.182.557l1.285 5.385a.562.562 0 0 1-.84.61l-4.725-2.885a.562.562 0 0 0-.586 0L6.982 20.54a.562.562 0 0 1-.84-.61l1.285-5.386a.562.562 0 0 0-.182-.557l-4.204-3.601a.562.562 0 0 1 .321-.988l5.518-.442a.563.563 0 0 0 .475-.345L11.48 3.5Z"/></svg>`;

  function setStarSaved(btn, saved) {
    const base = 'star-btn w-8 h-8 rounded-lg flex items-center justify-center transition-all border';
    const on   = 'border-brand bg-teal-50 text-brand';
    const off  = 'border-slate-200 bg-white text-slate-400 hover:border-brand hover:text-brand';
    btn.className = `${base} ${saved ? on : off}`;
    btn.title = saved ? 'Remove from saved jobs' : 'Save job';
    btn.setAttribute('aria-label', btn.title);
    btn.innerHTML = saved ? STAR_FILLED : STAR_OUTLINE;
  }

  const loadingEl = document.getElementById('loading');
  const errorEl = document.getElementById('error');
  const contentEl = document.getElementById('content');

  function show(el) { el.style.display = el === errorEl ? 'flex' : 'block'; }
  function hide(el) { el.style.display = 'none'; }

  // ── Back navigation ─────────────────────────────────────────────────
  // Prefer real browser back (restores the caller's scroll/pagination/filter
  // state via bfcache) and only fall back to a fixed destination when there's
  // no same-tab history to go back to (e.g. dashboard.html opened directly).
  const backBtn = document.getElementById('backBtn');
  if (backBtn) {
    backBtn.addEventListener('click', () => {
      if (window.history.length > 1) window.history.back();
      else window.location.href = '/profile#history';
    });
  }

  function showError(msg) {
    hide(loadingEl);
    hide(contentEl);
    document.getElementById('errorMessage').textContent = msg;
    show(errorEl);
  }

  document.addEventListener('DOMContentLoaded', async function() {
    show(loadingEl);
    let data;
    try {
      const raw = sessionStorage.getItem('analysisResult');
      if (!raw) {
        showError('No analysis result found. Please upload a resume from the home page.');
        return;
      }
      data = JSON.parse(raw);
    } catch (e) {
      showError('Could not load analysis result: ' + e.message);
      return;
    }

    if (!data || !data.success) {
      showError(data && data.error ? data.error : 'Analysis was unsuccessful.');
      return;
    }

    // Fetch auth + bookmarks in parallel before rendering job cards
    try {
      const [authFetch, bmFetch] = await Promise.allSettled([
        fetch('/api/auth/me', { credentials: 'include' }),
        fetch('/api/bookmarks', { credentials: 'include' }),
      ]);
      if (authFetch.status === 'fulfilled' && authFetch.value.ok) {
        const { user } = await authFetch.value.json();
        if (user) {
          bookmarkState.isLoggedIn = true;
          if (bmFetch.status === 'fulfilled' && bmFetch.value.ok) {
            const bms = await bmFetch.value.json();
            if (Array.isArray(bms)) {
              bms.forEach(bm => { if (bm.url) bookmarkState.savedMap.set(bm.url, bm.id); });
            }
          }
        }
      }
    } catch {}

    try {
      render(data);
      hide(loadingEl);
      show(contentEl);
      setupNavigation();
    } catch (e) {
      console.error(e);
      showError('Could not render the report: ' + e.message);
    }
  });

  function render(data) {
    document.getElementById('fileName').textContent = (data.file && data.file.original_name) || 'resume';
    renderReportStrip(data);
    renderOverview(data);
    renderSuggestions(data);
    renderATSDetails(data);
    renderEntities(data);
    renderJobs(data);
  }

  // -----------------------------
  // REPORT HEADER STRIP
  // -----------------------------
  function renderReportStrip(data) {
    // File size (accurate, machine-read value — the stored result carries no timestamp)
    const sizeEl = document.getElementById('reportSize');
    if (sizeEl) {
      const bytes = (data.file && data.file.size_bytes) || 0;
      sizeEl.textContent = bytes ? fmtBytes(bytes) : '—';
    }
    // Real check count across all ATS categories
    const checksEl = document.getElementById('reportChecks');
    if (checksEl) {
      const cats = (data.stage4b_ats && data.stage4b_ats.category_scores) || {};
      const n = Object.values(cats).reduce((sum, c) => sum + ((c.checks || []).length), 0);
      checksEl.textContent = n > 0 ? `${n}-check audit` : 'ATS audit';
    }
    // Overall score
    const scoreEl = document.getElementById('reportScore');
    if (scoreEl) {
      const score = (data.stage4b_ats && data.stage4b_ats.score) || 0;
      scoreEl.textContent = score;
    }
  }

  function fmtBytes(b) {
    if (b < 1024) return b + ' B';
    if (b < 1048576) return (b / 1024).toFixed(1) + ' KB';
    return (b / 1048576).toFixed(1) + ' MB';
  }

  // -----------------------------
  // OVERVIEW
  // -----------------------------
  function renderOverview(data) {
    const ats = data.stage4b_ats || {};
    const score = ats.score || 0;

    // Number animation
    animateCount('overviewScore', 0, score, 1200);

    // Verdict
    const verdict = getVerdict(score);
    const tag = document.getElementById('verdictTag');
    tag.textContent = verdict.label;
    tag.style.background = verdict.bg;
    tag.style.color = verdict.color;
    document.getElementById('verdictDesc').textContent = verdict.desc;

    // Score circle fill
    const circumference = 2 * Math.PI * 84;
    const fillLength = (score / 100) * circumference;
    const circle = document.getElementById('scoreCircleFill');
    setTimeout(() => {
      circle.setAttribute('stroke-dasharray', `${fillLength} ${circumference}`);
    }, 100);

    // Category breakdown bars
    renderCategoryBars(ats);

    // Quick stats
    const cls = data.stage4a_classification || {};
    document.getElementById('topCategory').textContent = cls.predicted_category || '—';
    const detailEl = document.getElementById('topCategoryDetail');
    if (cls.category_source === 'llm_assisted') {
      // The classifier was uncertain and the category was refined by the LLM, so
      // the raw classifier probability (often single-digit) is misleading — show
      // an "AI-assisted" chip instead. The reasoning is surfaced on hover.
      const reason = escapeHtml(cls.category_reason ||
        'Category refined by AI because the classifier was uncertain');
      detailEl.innerHTML =
        `<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-teal-50 text-teal-700 ` +
        `text-[10px] font-semibold uppercase tracking-wider font-sans" title="${reason}">` +
        `<svg class="w-2.5 h-2.5" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">` +
        `<path d="M12 2l2.35 6.9L21 11l-6.65 2.1L12 20l-2.35-6.9L3 11l6.65-2.1L12 2z"/></svg>` +
        `AI-assisted</span>`;
    } else {
      const topPct = (cls.top_3 && cls.top_3[0]) ? (cls.top_3[0].probability * 100).toFixed(1) : '0';
      detailEl.textContent = `${topPct}% confidence`;
    }

    const sug = data.stage5_suggestions || {};
    const totalSug = sug.total || 0;
    document.getElementById('suggestionCount').textContent = totalSug;
    const sevCounts = sug.by_severity || {};
    const critical = (sevCounts.critical || []).length;
    const important = (sevCounts.important || []).length;
    const minor = (sevCounts.minor || []).length;
    document.getElementById('suggestionDetail').textContent = `${critical} critical · ${important} important · ${minor} minor`;

    // Sidebar badge
    if (totalSug > 0) {
      const badge = document.getElementById('sugBadge');
      badge.textContent = totalSug;
      badge.classList.remove('hidden');
    }

    const jobs = data.stage4c_jobs || {};
    // Overview summarises the default ("All") view, which is capped for display.
    const jobCount = Math.min((jobs.matches && jobs.matches.length) || 0, JOBS_DISPLAY_CAP);
    document.getElementById('jobsCount').textContent = jobCount;
    if (jobCount > 0) {
      document.getElementById('jobsDetail').textContent = `Top match: ${jobs.matches[0].match_score}%`;
      const jBadge = document.getElementById('jobsBadge');
      jBadge.textContent = jobCount;
      jBadge.classList.remove('hidden');
    } else {
      document.getElementById('jobsDetail').textContent = 'No matches found';
    }
  }

  function renderCategoryBars(ats) {
    const container = document.getElementById('categoryList');
    container.innerHTML = '';
    const cats = ats.category_scores || {};

    if (Object.keys(cats).length === 0) {
      container.innerHTML = '<div class="text-sm text-slate-400 py-8 text-center">Category data unavailable. The hybrid scorer may need updating to pass category_scores through.</div>';
      return;
    }

    Object.entries(cats).forEach(([catKey, cat]) => {
      const meta = CATEGORY_META[catKey];
      if (!meta) return;

      const pct = cat.percentage != null ? cat.percentage : 0;
      const weight = cat.weight || 0;
      const displayScore = cat.display_score != null ? cat.display_score : Math.round(cat.weighted_contribution || 0);
      const checksCount = (cat.checks || []).length;
      const passCount = (cat.checks || []).filter(c => c.pass).length;

      const row = document.createElement('div');
      row.innerHTML = `
        <div class="flex items-center justify-between mb-1.5">
          <div class="flex items-center gap-2">
            <span class="inline-block w-2 h-2 rounded-full" style="background:${meta.color};"></span>
            <span class="text-sm font-semibold text-slate-900">${meta.label}</span>
            <span class="text-[11px] font-medium text-slate-400">· ${weight}% weight</span>
          </div>
          <div class="text-sm font-bold text-slate-900">
            ${displayScore}<span class="text-slate-400 font-medium">/${weight}</span>
          </div>
        </div>
        <div class="cat-bar-track">
          <div class="cat-bar-fill" data-target="${pct}" style="background:${meta.color};"></div>
        </div>
        <div class="flex items-center justify-between mt-1.5">
          <span class="text-[11px] text-slate-500">${pct.toFixed(0)}% achieved</span>
          <span class="text-[11px] text-slate-500">${passCount}/${checksCount} checks passing</span>
        </div>
      `;
      container.appendChild(row);
    });

    // Trigger bar animations
    setTimeout(() => {
      container.querySelectorAll('.cat-bar-fill').forEach(bar => {
        bar.style.width = bar.dataset.target + '%';
      });
    }, 100);
  }

  // -----------------------------
  // SUGGESTIONS
  // -----------------------------
  function renderSuggestions(data) {
    const list = document.getElementById('suggestionsList');
    list.innerHTML = '';
    const suggestions = (data.stage5_suggestions && data.stage5_suggestions.by_severity) || {};
    const order = ['critical', 'important', 'minor'];
    const severityDot = {
      critical:  'bg-rose-500',
      important: 'bg-amber-500',
      minor:     'bg-slate-400',
    };
    const severityText = {
      critical:  'text-rose-600',
      important: 'text-amber-600',
      minor:     'text-slate-500',
    };

    let any = false;
    order.forEach(severity => {
      const items = suggestions[severity] || [];
      items.forEach((item) => {
        any = true;
        const card = document.createElement('div');
        card.className = 'bg-white border border-slate-200/60 rounded-2xl shadow-[0_8px_30px_rgba(0,0,0,0.06)] p-6';
        const hasDetails = item.fix_advice || item.template;
        card.innerHTML = `
          <div class="flex items-center gap-2 mb-2.5">
            <span class="w-2 h-2 rounded-full ${severityDot[severity]}"></span>
            <span class="font-mono text-[10px] font-semibold uppercase tracking-widest ${severityText[severity]}">
              ${SEVERITY_LABELS[severity] || severity}
            </span>
          </div>
          <h3 class="font-display text-lg font-semibold text-slate-900 leading-snug">${escapeHtml(item.title || 'Suggestion')}</h3>
          <p class="text-sm text-slate-500 leading-relaxed mt-2">${escapeHtml(item.explanation || item.issue_detected || '')}</p>
          ${hasDetails ? `
            <details class="mt-4">
              <summary class="cursor-pointer select-none text-sm font-medium text-accent hover:text-accent-dark transition inline-flex items-center gap-1.5">
                <span class="sug-caret">▸</span> How to fix
              </summary>
              <div class="mt-3 space-y-2">
                ${item.fix_advice ? `
                  <div class="bg-slate-50 border border-slate-100 rounded-xl p-4 text-sm text-slate-600 leading-relaxed">
                    ${escapeHtml(item.fix_advice)}
                  </div>` : ''}
                ${item.template ? `
                  <div class="bg-slate-50 border border-slate-100 rounded-xl p-4 text-xs font-mono whitespace-pre-wrap text-slate-600">
                    <div class="text-[10px] font-semibold uppercase tracking-widest text-slate-400 mb-1.5 font-sans">Example</div>
<div>${escapeHtml(item.template).split('\n').map(l => l.trim()).join('\n')}</div>
                  </div>` : ''}
              </div>
            </details>
          ` : ''}
        `;
        list.appendChild(card);
      });
    });

    if (!any) {
      list.innerHTML = `
        <div class="bg-white border border-slate-200/60 rounded-2xl shadow-[0_8px_30px_rgba(0,0,0,0.06)] p-8 text-center">
          <div class="w-12 h-12 mx-auto mb-3 bg-emerald-100 rounded-xl flex items-center justify-center">
            <svg class="w-6 h-6 text-emerald-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>
          </div>
          <p class="text-sm text-slate-600">No suggestions — your resume looks great.</p>
        </div>
      `;
    }
  }

  // -----------------------------
  // ATS DETAILED BREAKDOWN
  // -----------------------------
  function renderATSDetails(data) {
    const cats = (data.stage4b_ats && data.stage4b_ats.category_scores) || {};
    const tabs = document.querySelectorAll('.tab-btn');

    tabs.forEach(tab => {
      tab.addEventListener('click', () => {
        tabs.forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        const catKey = tab.dataset.cat;
        renderCategoryChecks(catKey, cats[catKey]);
      });
    });

    // Default tab
    renderCategoryChecks('keywords', cats.keywords);
  }

  function renderCategoryChecks(catKey, catData) {
    const container = document.getElementById('checksContent');
    container.innerHTML = '';

    if (!catData) {
      container.innerHTML = `
        <div class="text-center py-12 text-slate-400 text-sm">
          <div class="mb-2">Category data unavailable</div>
          <div class="text-xs">Make sure the hybrid scorer is passing category_scores through to the API.</div>
        </div>
      `;
      return;
    }

    const meta = CATEGORY_META[catKey];

    // Category summary
    const summary = document.createElement('div');
    summary.className = 'flex justify-between items-center pb-4 border-b border-slate-100 mb-3';
    summary.innerHTML = `
      <div>
        <div class="text-sm text-slate-600 mb-1">${meta.description}</div>
        <div class="text-[11px] text-slate-400">Category weight: ${catData.weight}% of total ATS score</div>
      </div>
      <div class="text-right">
        <div class="text-2xl font-extrabold" style="color:${meta.color};">${catData.percentage.toFixed(0)}%</div>
        <div class="text-[11px] text-slate-400 mt-0.5">category score</div>
      </div>
    `;
    container.appendChild(summary);

    // Check rows
    (catData.checks || []).forEach(check => {
      const row = document.createElement('div');
      row.className = 'check-row';
      const label = CHECK_LABELS[check.name] || check.name.replace(/_/g, ' ');
      const statusClass = check.pass ? 'bg-emerald-100 text-emerald-700' : 'bg-red-100 text-red-700';
      const statusIcon = check.pass ? '✓' : '✗';
      row.innerHTML = `
        <div>
          <div class="text-sm font-semibold text-slate-900">${label}</div>
          <div class="text-xs text-slate-500 mt-0.5 leading-relaxed">${escapeHtml(check.note || '')}</div>
        </div>
        <div class="text-sm font-mono font-medium text-slate-600">${check.score}/${check.max}</div>
        <div class="w-7 h-7 rounded-lg flex items-center justify-center text-sm font-bold ${statusClass}">${statusIcon}</div>
      `;
      container.appendChild(row);
    });
  }

  // -----------------------------
  // ENTITIES
  // -----------------------------
  function renderEntities(data) {
    const container = document.getElementById('entitiesContent');
    container.innerHTML = '';
    const e = data.stage3_entities || {};

    const contact = e.contact || {};
    if (contact.email || contact.phone || contact.linkedin || contact.github) {
      const group = document.createElement('div');
      group.className = 'mb-5';
      group.innerHTML = `<div class="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2">Contact</div>`;
      const chips = document.createElement('div');
      chips.className = 'flex flex-wrap gap-1.5';
      ['email', 'phone', 'linkedin', 'github'].forEach(k => {
        if (contact[k]) {
          const chip = document.createElement('span');
          chip.className = 'entity-chip';
          chip.textContent = `${k}: ${contact[k]}`;
          chips.appendChild(chip);
        }
      });
      group.appendChild(chips);
      container.appendChild(group);
    }

    const groups = [
      { key: 'skills', label: 'Skills detected', limit: 50, chipClass: 'entity-chip entity-chip-skill' },
      { key: 'organizations', label: 'Organisations', limit: 30, chipClass: 'entity-chip' },
      { key: 'locations', label: 'Locations', limit: 20, chipClass: 'entity-chip' },
      { key: 'dates', label: 'Dates', limit: 30, chipClass: 'entity-chip' },
    ];

    groups.forEach(group => {
      const arr = e[group.key];
      if (!Array.isArray(arr) || arr.length === 0) return;
      const div = document.createElement('div');
      div.className = 'mb-5';
      div.innerHTML = `<div class="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2">${group.label} <span class="font-normal normal-case tracking-normal text-slate-400">(${arr.length})</span></div>`;
      const chips = document.createElement('div');
      chips.className = 'flex flex-wrap gap-1.5';
      arr.slice(0, group.limit).forEach(item => {
        const chip = document.createElement('span');
        chip.className = group.chipClass;
        chip.textContent = item;
        chips.appendChild(chip);
      });
      if (arr.length > group.limit) {
        const more = document.createElement('span');
        more.className = 'entity-chip';
        more.style.color = '#94a3b8';
        more.textContent = `+ ${arr.length - group.limit} more`;
        chips.appendChild(more);
      }
      div.appendChild(chips);
      container.appendChild(div);
    });

    if (container.children.length === 0) {
      container.innerHTML = '<div class="text-sm text-slate-400">No entities detected.</div>';
    }
  }

  // -----------------------------
  // JOBS
  // -----------------------------
  const PAGE_SIZE = 10;
  const JOBS_DISPLAY_CAP = 30;      // top-N shown for any single filter (client-side cap)
  const JOBS_THIN_THRESHOLD = 5;    // at/below this, show an "only N ... found" note

  let _jobsFullPool = [];           // full floored pool from backend (all >= score floor)
  let _jobsAllMatches = [];         // current filtered + capped view being paginated
  let _jobsCurrentPage = 1;
  let _jobsFilter = 'All';          // 'All' | 'Internship' | 'Full-time' | 'Part-time' | 'Contract'
  let _jobsEmptyMessage = 'No matching jobs found at this time.';  // context-aware empty state

  function renderJobs(data) {
    // Backend sends the FULL floored pool; type-filtering + the top-30 cap are
    // client-side, so switching filters never triggers a new API call.
    _jobsFullPool = (data.stage4c_jobs && data.stage4c_jobs.matches) || [];
    _jobsFilter = 'All';
    _renderJobsSourceNote((data.stage4c_jobs && data.stage4c_jobs.source_errors) || {});
    _setupJobsFilterBar();
    _applyJobsFilter();
  }

  // Distinguishes "this source errored" (e.g. quota exceeded, timeout) from
  // "this source genuinely returned no matches" — the two look identical in
  // per_source_counts alone (both are 0), which is what made a real LinkedIn
  // quota outage look like a rendering bug. source_errors only contains a key
  // for a source that actually failed; a source with 0 results but no error
  // entry stays silent here (that's a legitimate empty result, not a failure).
  function _renderJobsSourceNote(sourceErrors) {
    const note = document.getElementById('jobsSourceNote');
    if (!note) return;
    const failed = Object.keys(sourceErrors || {}).filter(k => sourceErrors[k]);
    if (failed.length === 0) {
      note.classList.add('hidden');
      note.textContent = '';
      return;
    }

    const LABELS = { jsearch: 'JSearch', linkedin: 'LinkedIn Job Search' };
    const reasonFor = (msg) => /429|quota/i.test(msg || '') ? 'monthly quota reached' : 'temporary issue';

    const failedText = failed
      .map(src => `${LABELS[src] || src} temporarily unavailable (${reasonFor(sourceErrors[src])})`)
      .join('; ');
    const remaining = ['jsearch', 'linkedin'].filter(s => !failed.includes(s));
    const tail = remaining.length
      ? `showing ${remaining.map(s => LABELS[s] || s).join(' and ')} results only.`
      : 'no live job sources available right now.';

    note.textContent = `${failedText} — ${tail}`;
    note.classList.remove('hidden');
  }

  function _setupJobsFilterBar() {
    const bar = document.getElementById('jobsFilterBar');
    if (!bar) return;
    // No control when there is nothing to filter.
    if (_jobsFullPool.length === 0) { bar.classList.add('hidden'); return; }
    bar.classList.remove('hidden');
    bar.querySelectorAll('.jobs-filter-btn').forEach(btn => {
      btn.onclick = () => {            // assignment (not addEventListener) => no double-binding
        _jobsFilter = btn.dataset.type || 'All';
        _applyJobsFilter();
      };
    });
  }

  function _applyJobsFilter() {
    const note = document.getElementById('jobsFilterNote');
    const setNote = (msg) => {
      if (!note) return;
      if (msg) { note.textContent = msg; note.classList.remove('hidden'); }
      else     { note.textContent = ''; note.classList.add('hidden'); }
    };

    let filtered;
    _jobsEmptyMessage = 'No matching jobs found at this time.';
    if (_jobsFilter === 'All') {
      filtered = _jobsFullPool;
      setNote('');
    } else {
      const ofType = _jobsFullPool.filter(j => (j.employment_type || 'Other') === _jobsFilter);
      if (ofType.length === 0) {
        // Stay on the selected filter — don't auto-switch back to "All" or tell
        // the user to do so; that tab is right there if they want it.
        filtered = [];
        _jobsEmptyMessage = `No ${_jobsFilter} roles found in your matches.`;
        setNote('');
      } else {
        filtered = ofType;
        if (ofType.length <= JOBS_THIN_THRESHOLD) {
          setNote(`Only ${ofType.length} ${_jobsFilter} role${ofType.length === 1 ? '' : 's'} found in your matches.`);
        } else {
          setNote('');
        }
      }
    }

    _jobsAllMatches = filtered.slice(0, JOBS_DISPLAY_CAP);  // top-N display cap
    _jobsCurrentPage = 1;                                   // reset pagination on filter change
    _renderJobsPage();

    // Active-button state + count badge (reflects the current displayed set)
    document.querySelectorAll('.jobs-filter-btn').forEach(b =>
      b.classList.toggle('active', (b.dataset.type || 'All') === _jobsFilter));
    const jBadge = document.getElementById('jobsBadge');
    if (jBadge) {
      jBadge.textContent = _jobsAllMatches.length;
      jBadge.classList.toggle('hidden', _jobsAllMatches.length === 0);
    }
  }

  function _buildJobCard(job) {
    const card = document.createElement('div');
    card.className = 'bg-white border border-slate-200/60 rounded-2xl shadow-[0_8px_30px_rgba(0,0,0,0.06)] p-6 transition-all';

    const match = job.match_score || 0;
    let matchBg, matchColor;
    if (match >= 60)      { matchBg = 'bg-emerald-100'; matchColor = 'text-emerald-700'; }
    else if (match >= 40) { matchBg = 'bg-teal-100';    matchColor = 'text-teal-700'; }
    else                  { matchBg = 'bg-slate-100';   matchColor = 'text-slate-600'; }

    const jobUrl   = job.url || '';
    const isSaved  = !!jobUrl && bookmarkState.savedMap.has(jobUrl);
    const starCls  = isSaved
      ? 'border-brand bg-teal-50 text-brand'
      : 'border-slate-200 bg-white text-slate-400 hover:border-brand hover:text-brand';
    const starTitle = isSaved ? 'Remove from saved jobs' : 'Save job';
    const srcInfo  = _describeJobSource(job);

    card.innerHTML = `
      <div class="flex items-start justify-between gap-4">
        <div class="flex-1 min-w-0">
          <h3 class="font-display text-base font-semibold text-slate-900 leading-tight">${escapeHtml(job.title || 'Untitled')}</h3>
          <div class="text-sm text-slate-600 mt-0.5">${escapeHtml(job.company || 'Unknown company')}</div>
          <div class="flex flex-wrap items-center gap-1.5 mt-1.5">
            ${job.source ? `<span class="font-mono text-[10px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded ${job.source === 'linkedin' ? 'bg-sky-50 text-sky-700' : 'bg-slate-100 text-slate-600'}">${srcInfo.main}${srcInfo.sub ? `<span class="font-normal normal-case tracking-normal opacity-70"> · ${escapeHtml(srcInfo.sub)}</span>` : ''}</span>` : ''}
            ${job.employment_type ? `<span class="font-mono text-[10px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded bg-teal-50 text-teal-700">${escapeHtml(job.employment_type)}</span>` : ''}
          </div>
          <div class="flex flex-wrap gap-3 mt-3 text-xs text-slate-500">
            ${job.location ? `
              <div class="flex items-center gap-1">
                <svg class="w-3 h-3" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
                ${escapeHtml(job.location)}
              </div>` : ''}
            ${job.salary ? `
              <div class="flex items-center gap-1">
                <svg class="w-3 h-3" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>
                ${escapeHtml(job.salary)}
              </div>` : ''}
          </div>
          ${jobUrl ? `<a href="${escapeAttr(jobUrl)}" target="_blank" rel="noopener noreferrer" class="inline-block mt-3 text-sm font-semibold text-brand hover:text-brand-dark transition">View opportunity →</a>` : ''}
        </div>
        <div class="flex items-start gap-2 flex-shrink-0">
          <div class="relative">
            <button class="star-btn w-8 h-8 rounded-lg flex items-center justify-center transition-all border ${starCls}"
                    title="${starTitle}" aria-label="${starTitle}">
              ${isSaved ? STAR_FILLED : STAR_OUTLINE}
            </button>
            <div class="star-tooltip hidden absolute right-0 top-full mt-2 z-20 bg-slate-900 text-white text-xs rounded-lg px-3 py-2 shadow-lg whitespace-nowrap">
              <a href="/login.html" class="text-teal-300 hover:text-teal-200 font-medium">Sign in</a> to save jobs
            </div>
          </div>
          <div class="flex flex-col items-center flex-shrink-0">
            <div class="w-14 h-14 rounded-full flex items-center justify-center font-display font-semibold text-lg ${matchBg} ${matchColor}">${match}</div>
            <div class="font-mono text-[9px] font-semibold uppercase tracking-widest text-slate-400 mt-1.5">Match</div>
          </div>
        </div>
      </div>
    `;

    const starBtn = card.querySelector('.star-btn');
    const tooltip = card.querySelector('.star-tooltip');

    starBtn.addEventListener('click', async () => {
      if (!bookmarkState.isLoggedIn) {
        tooltip.classList.remove('hidden');
        setTimeout(() => tooltip.classList.add('hidden'), 3000);
        return;
      }

      const alreadySaved = bookmarkState.savedMap.has(jobUrl);
      setStarSaved(starBtn, !alreadySaved);

      try {
        if (alreadySaved) {
          const bmId = bookmarkState.savedMap.get(jobUrl);
          const r = await fetch(`/api/bookmarks/${bmId}`, { method: 'DELETE', credentials: 'include' });
          if (!r.ok) throw new Error('delete failed');
          bookmarkState.savedMap.delete(jobUrl);
        } else {
          const r = await fetch('/api/bookmarks', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              job_title:   job.title    || '',
              company:     job.company  || '',
              location:    job.location || '',
              url:         jobUrl,
              match_score: job.match_score,
            }),
          });
          if (!r.ok) throw new Error('create failed');
          const bm = await r.json();
          bookmarkState.savedMap.set(jobUrl, bm.id);
        }
      } catch {
        setStarSaved(starBtn, alreadySaved);
      }
    });

    return card;
  }

  function _renderJobsPage() {
    const list = document.getElementById('jobsList');
    const pagination = document.getElementById('jobsPagination');
    list.innerHTML = '';

    if (_jobsAllMatches.length === 0) {
      list.innerHTML = `
        <div class="bg-white border border-slate-200/60 rounded-2xl shadow-[0_8px_30px_rgba(0,0,0,0.06)] p-8 text-center text-sm text-slate-500">
          ${escapeHtml(_jobsEmptyMessage)}
        </div>
      `;
      pagination.innerHTML = '';
      return;
    }

    const start = (_jobsCurrentPage - 1) * PAGE_SIZE;
    _jobsAllMatches.slice(start, start + PAGE_SIZE).forEach(job => {
      list.appendChild(_buildJobCard(job));
    });

    _renderJobsPagination();
  }

  function _renderJobsPagination() {
    const container = document.getElementById('jobsPagination');
    const totalPages = Math.ceil(_jobsAllMatches.length / PAGE_SIZE);

    if (totalPages <= 1) {
      container.innerHTML = '';
      return;
    }

    const base = 'px-4 py-1.5 text-sm font-medium rounded-full border transition';
    const active = 'border-slate-200 bg-white text-slate-600 hover:border-accent hover:text-accent';
    const disabled = 'border-slate-100 bg-slate-50 text-slate-300 cursor-not-allowed';
    const isPrev = _jobsCurrentPage > 1;
    const isNext = _jobsCurrentPage < totalPages;

    container.innerHTML = `
      <div class="flex items-center justify-center gap-3 mt-6">
        <button id="jobsPrev" class="${base} ${isPrev ? active : disabled}" ${isPrev ? '' : 'disabled'}>← Prev</button>
        <span class="text-sm text-slate-500 font-medium">Page ${_jobsCurrentPage} of ${totalPages}</span>
        <button id="jobsNext" class="${base} ${isNext ? active : disabled}" ${isNext ? '' : 'disabled'}>Next →</button>
      </div>
    `;

    const scrollToJobs = () => {
      // scroll-margin-top on the section accounts for the two sticky bars
      document.getElementById('jobs').scrollIntoView({
        behavior: prefersReduced() ? 'auto' : 'smooth',
        block: 'start',
      });
    };

    if (isPrev) {
      document.getElementById('jobsPrev').addEventListener('click', () => {
        _jobsCurrentPage--;
        _renderJobsPage();
        scrollToJobs();
      });
    }
    if (isNext) {
      document.getElementById('jobsNext').addEventListener('click', () => {
        _jobsCurrentPage++;
        _renderJobsPage();
        scrollToJobs();
      });
    }
  }

  // -----------------------------
  // NAVIGATION
  // -----------------------------
  const TAB_SECTIONS = ['overview', 'suggestions', 'ats', 'entities', 'jobs'];

  function prefersReduced() {
    return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  function showSection(targetId) {
    if (!TAB_SECTIONS.includes(targetId)) return;
    TAB_SECTIONS.forEach(id => {
      const el = document.getElementById(id);
      if (el) el.style.display = (id === targetId) ? '' : 'none';
    });
    setActive(targetId);
    // Land at the top of the newly selected panel (below the sticky bars)
    window.scrollTo({ top: 0, behavior: prefersReduced() ? 'auto' : 'smooth' });
  }

  function setupNavigation() {
    document.querySelectorAll('.nav-btn[data-target]').forEach(btn => {
      btn.addEventListener('click', () => showSection(btn.dataset.target));
    });
    // Tab panels: Overview is default; the rest hidden (no IntersectionObserver)
    showSection('overview');
  }

  function setActive(targetId) {
    document.querySelectorAll('.nav-btn[data-target]').forEach(b => b.classList.remove('active'));
    const btn = document.querySelector(`.nav-btn[data-target="${targetId}"]`);
    if (btn) btn.classList.add('active');
  }

  // -----------------------------
  // HELPERS
  // -----------------------------
  function getVerdict(score) {
    if (score >= 85) {
      return { label: 'Excellent', bg: '#d1fae5', color: '#065f46', desc: 'Highly ATS-compatible. Minor tweaks at best.' };
    }
    if (score >= 70) {
      return { label: 'Good', bg: '#ccfbf1', color: '#0f766e', desc: 'Solid foundation with room for improvement.' };
    }
    if (score >= 55) {
      return { label: 'Fair', bg: '#fef3c7', color: '#854d0e', desc: 'Several issues to address before applying.' };
    }
    return { label: 'Needs Work', bg: '#fee2e2', color: '#991b1b', desc: 'Substantial revisions recommended.' };
  }

  function animateCount(elementId, from, to, duration) {
    const el = document.getElementById(elementId);
    if (!el) return;
    const start = performance.now();
    function tick(now) {
      const elapsed = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - elapsed, 3);
      const value = Math.round(from + (to - from) * eased);
      el.textContent = value;
      if (elapsed < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  // ── Job source badge ─────────────────────────────────────────────────
  // `job.source` records which API fetched the job ('jsearch' | 'linkedin'),
  // NOT which site is hosting the actual posting. JSearch is an aggregator —
  // it commonly returns jobs whose URL is on linkedin.com, indeed.com, etc.
  // Display-only clarifier: a JSearch job linking to a recognisable board gets
  // a "via <board>" sub-label so it's never mistaken for the dedicated
  // LinkedIn Job Search API (source === 'linkedin').
  const KNOWN_JOB_BOARDS = [
    { match: 'linkedin.com',     label: 'LinkedIn' },
    { match: 'indeed.com',       label: 'Indeed' },
    { match: 'glassdoor.com',    label: 'Glassdoor' },
    { match: 'ziprecruiter.com', label: 'ZipRecruiter' },
  ];

  function _urlHostBoard(url) {
    if (!url) return null;
    try {
      const host = new URL(url).hostname.toLowerCase();
      const board = KNOWN_JOB_BOARDS.find(b => host.includes(b.match));
      return board ? board.label : null;
    } catch {
      return null; // malformed/relative URL — degrade gracefully, no crash
    }
  }

  // Returns { main, sub } — `main` is the primary badge text, `sub` an
  // optional lighter "via X" clarifier (only ever set for jsearch jobs).
  function _describeJobSource(job) {
    if (job.source === 'linkedin') {
      return { main: 'LinkedIn', sub: null }; // dedicated LinkedIn Job Search API
    }
    const board = _urlHostBoard(job.url);
    return board ? { main: 'JSearch', sub: `via ${board}` } : { main: 'JSearch', sub: null };
  }

  function escapeHtml(str) {
    if (str == null) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function escapeAttr(str) { return escapeHtml(str); }

})();
