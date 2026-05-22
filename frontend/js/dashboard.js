// === Load data from sessionStorage ===
const analysisData = sessionStorage.getItem('analysisResult');
const fileName = sessionStorage.getItem('fileName') || 'resume.txt';

const loadingState = document.getElementById('loading-state');
const errorState = document.getElementById('error-state');
const resultsContent = document.getElementById('results-content');

if (!analysisData) {
    loadingState.classList.add('hidden');
    errorState.classList.remove('hidden');
} else {
    try {
        const data = JSON.parse(analysisData);
        renderDashboard(data, fileName);
        loadingState.classList.add('hidden');
        resultsContent.classList.remove('hidden');
    } catch (err) {
        console.error('Failed to render dashboard:', err);
        loadingState.classList.add('hidden');
        errorState.classList.remove('hidden');
    }
}

// === Main render function ===
function renderDashboard(data, fileName) {
    // File name
    document.getElementById('file-display-name').textContent = fileName;
    
    // === ATS Score card ===
    const atsScore = data.stage4b_ats?.score ?? 0;
    document.getElementById('ats-score').textContent = atsScore;
    
    const atsBar = document.getElementById('ats-bar');
    const atsBadge = document.getElementById('ats-badge');
    
    setTimeout(() => {
        atsBar.style.width = atsScore + '%';
    }, 100);
    
    let badgeColor, badgeText, barColor, summary;
    if (atsScore >= 80) {
        badgeColor = 'bg-emerald-100 text-emerald-700';
        badgeText = 'Excellent';
        barColor = 'bg-emerald-500';
        summary = 'Resume is highly ATS-compatible';
    } else if (atsScore >= 60) {
        badgeColor = 'bg-amber-100 text-amber-700';
        badgeText = 'Good';
        barColor = 'bg-amber-500';
        summary = 'Some improvements recommended';
    } else if (atsScore >= 40) {
        badgeColor = 'bg-orange-100 text-orange-700';
        badgeText = 'Needs work';
        barColor = 'bg-orange-500';
        summary = 'Multiple issues to address';
    } else {
        badgeColor = 'bg-red-100 text-red-700';
        badgeText = 'Critical';
        barColor = 'bg-red-500';
        summary = 'Major revisions needed';
    }
    atsBadge.className = `px-2 py-1 rounded-md text-xs font-bold uppercase ${badgeColor}`;
    atsBadge.textContent = badgeText;
    atsBar.className = `h-full rounded-full transition-all duration-1000 ease-out ${barColor}`;
    document.getElementById('ats-breakdown-summary').textContent = summary;
    
    // === Predicted category ===
    const topCategory = data.stage4a_classification?.predicted_category ?? 'Unknown';
    document.getElementById('predicted-category').textContent = topCategory;
    
    const top3 = data.stage4a_classification?.top_3 ?? [];
    const categoryList = document.getElementById('category-list');
    categoryList.innerHTML = top3.map((cat, i) => `
        <div class="flex items-center justify-between text-slate-600">
            <span>${i + 1}. ${cat.category}</span>
            <span class="font-mono font-semibold">${(cat.probability * 100).toFixed(1)}%</span>
        </div>
    `).join('');
    
    // === Job count ===
    const jobs = data.stage4c_jobs?.matches ?? [];
    document.getElementById('jobs-count').textContent = jobs.length;
    if (jobs.length > 0) {
        const topMatch = jobs[0].match_score ?? 0;
        document.getElementById('jobs-summary').textContent = `Top match: ${topMatch}% similarity`;
    } else {
        document.getElementById('jobs-summary').textContent = 'No jobs found';
    }
    
    // === ATS Breakdown grid ===
    const breakdown = data.stage4b_ats?.breakdown ?? {};
    const breakdownGrid = document.getElementById('ats-breakdown-grid');
    breakdownGrid.innerHTML = Object.entries(breakdown).map(([key, check]) => {
        const passed = check.pass;
        const score = check.score;
        const max = check.max;
        const name = key.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
        
        return `
            <div class="bg-white border border-slate-200 rounded-xl p-3 hover:shadow-md transition">
                <div class="flex items-start justify-between mb-1">
                    <div class="text-xs font-semibold text-slate-600">${name}</div>
                    ${passed 
                        ? '<svg class="w-4 h-4 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="3" d="M5 13l4 4L19 7"/></svg>'
                        : '<svg class="w-4 h-4 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="3" d="M6 18L18 6M6 6l12 12"/></svg>'
                    }
                </div>
                <div class="flex items-baseline gap-1 mb-1">
                    <span class="text-xl font-black ${passed ? 'text-slate-900' : 'text-red-600'}">${score}</span>
                    <span class="text-xs text-slate-400">/${max}</span>
                </div>
                <div class="text-xs text-slate-500 leading-tight">${check.note ?? ''}</div>
            </div>
        `;
    }).join('');
    
    // === Suggestions ===
    const suggestions = data.stage5_suggestions?.by_severity ?? {};
    const allSuggestions = [
        ...(suggestions.critical ?? []).map(s => ({...s, severity: 'critical'})),
        ...(suggestions.important ?? []).map(s => ({...s, severity: 'important'})),
        ...(suggestions.minor ?? []).map(s => ({...s, severity: 'minor'})),
    ];
    
    document.getElementById('suggestions-count').textContent = allSuggestions.length;
    
    const suggestionsList = document.getElementById('suggestions-list');
    if (allSuggestions.length === 0) {
        suggestionsList.innerHTML = `
            <div class="bg-white border border-slate-200 rounded-2xl p-6 text-center text-slate-600">
                <div class="w-12 h-12 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-3">
                    <svg class="w-6 h-6 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
                    </svg>
                </div>
                <p class="font-semibold text-slate-900">Great news!</p>
                <p class="text-sm">No major improvements needed.</p>
            </div>
        `;
    } else {
        suggestionsList.innerHTML = allSuggestions.map(s => {
            const colorMap = {
                critical: { bg: 'bg-red-50', border: 'border-red-200', text: 'text-red-700', icon: 'bg-red-100 text-red-600' },
                important: { bg: 'bg-amber-50', border: 'border-amber-200', text: 'text-amber-700', icon: 'bg-amber-100 text-amber-600' },
                minor: { bg: 'bg-blue-50', border: 'border-blue-200', text: 'text-blue-700', icon: 'bg-blue-100 text-blue-600' },
            };
            const c = colorMap[s.severity];
            
            return `
                <div class="bg-white border ${c.border} rounded-2xl p-5 shadow-sm">
                    <div class="flex items-start gap-3">
                        <div class="w-10 h-10 ${c.icon} rounded-lg flex items-center justify-center flex-shrink-0">
                            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
                            </svg>
                        </div>
                        <div class="flex-1 min-w-0">
                            <div class="flex items-center gap-2 mb-1">
                                <span class="text-xs font-bold uppercase ${c.text}">${s.severity}</span>
                                <span class="text-xs text-slate-400">·</span>
                                <span class="text-xs text-slate-500">${s.source ?? 'Industry source'}</span>
                            </div>
                            <h3 class="font-bold text-slate-900 mb-2">${s.title ?? ''}</h3>
                            <p class="text-sm text-slate-600 mb-3 leading-relaxed">${s.explanation ?? ''}</p>
                            <div class="bg-slate-50 border border-slate-200 rounded-lg p-3">
                                <div class="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1">How to fix</div>
                                <p class="text-sm text-slate-700">${s.fix_advice ?? ''}</p>
                            </div>
                            ${s.template ? `
                                <div class="mt-2 bg-slate-900 text-slate-100 rounded-lg p-3 font-mono text-xs whitespace-pre-line">${s.template}</div>
                            ` : ''}
                        </div>
                    </div>
                </div>
            `;
        }).join('');
    }
    
    // === Job matches ===
    const jobsList = document.getElementById('jobs-list');
    if (jobs.length === 0) {
        jobsList.innerHTML = '<div class="bg-white border border-slate-200 rounded-2xl p-6 text-center text-slate-500">No jobs found</div>';
    } else {
        jobsList.innerHTML = jobs.map(job => {
            const matchPct = job.match_score ?? 0;
            let barColor = 'bg-slate-400';
            if (matchPct >= 60) barColor = 'bg-emerald-500';
            else if (matchPct >= 40) barColor = 'bg-blue-500';
            else if (matchPct >= 25) barColor = 'bg-amber-500';
            else barColor = 'bg-slate-400';
            
            return `
                <a href="${job.url}" target="_blank" class="block bg-white border border-slate-200 rounded-2xl p-5 shadow-sm hover:shadow-md hover:border-brand transition group">
                    <div class="flex items-start justify-between gap-4 mb-3">
                        <div class="min-w-0 flex-1">
                            <h3 class="font-bold text-slate-900 group-hover:text-brand transition mb-1">${job.title ?? 'Untitled'}</h3>
                            <p class="text-sm text-slate-600">${job.company ?? 'Unknown company'}</p>
                            <div class="flex flex-wrap items-center gap-2 mt-2 text-xs text-slate-500">
                                <span class="flex items-center gap-1">
                                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"/>
                                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"/>
                                    </svg>
                                    ${job.location ?? 'MY'}
                                </span>
                                ${job.employment_type ? `
                                    <span>·</span>
                                    <span>${job.employment_type}</span>
                                ` : ''}
                                ${job.is_remote ? `
                                    <span>·</span>
                                    <span class="px-1.5 py-0.5 bg-emerald-100 text-emerald-700 rounded font-semibold">Remote</span>
                                ` : ''}
                            </div>
                        </div>
                        <div class="text-right flex-shrink-0">
                            <div class="text-2xl font-black text-slate-900">${matchPct}%</div>
                            <div class="text-xs text-slate-500 font-medium">match</div>
                        </div>
                    </div>
                    <div class="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                        <div class="h-full ${barColor} rounded-full transition-all duration-1000" style="width: ${matchPct}%"></div>
                    </div>
                </a>
            `;
        }).join('');
    }
    
    // === Entities ===
    const entities = data.stage3_entities ?? {};
    
    const skillsContainer = document.getElementById('entities-skills');
    skillsContainer.innerHTML = (entities.skills ?? []).slice(0, 30).map(s => `
        <span class="px-3 py-1 bg-blue-50 text-blue-700 border border-blue-200 rounded-full text-sm font-medium">${s}</span>
    `).join('') || '<span class="text-sm text-slate-500">No skills detected</span>';
    
    const orgsContainer = document.getElementById('entities-orgs');
    orgsContainer.innerHTML = (entities.organizations ?? []).slice(0, 20).map(o => `
        <span class="px-3 py-1 bg-purple-50 text-purple-700 border border-purple-200 rounded-full text-sm font-medium">${o}</span>
    `).join('') || '<span class="text-sm text-slate-500">No organizations detected</span>';
    
    const contactContainer = document.getElementById('entities-contact');
    const contact = entities.contact ?? {};
    const contactItems = [];
    if (contact.email) contactItems.push(`<div><strong>Email:</strong> ${contact.email}</div>`);
    if (contact.phone) contactItems.push(`<div><strong>Phone:</strong> ${contact.phone}</div>`);
    if (contact.linkedin) contactItems.push(`<div><strong>LinkedIn:</strong> ${contact.linkedin}</div>`);
    if (contact.github) contactItems.push(`<div><strong>GitHub:</strong> ${contact.github}</div>`);
    contactContainer.innerHTML = contactItems.join('') || '<span class="text-slate-500">No contact info detected</span>';
}