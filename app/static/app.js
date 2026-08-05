'use strict';

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

const state = {
  receipt: null,
  backtest: null,
  language: 'en',
  judgeIndex: 0,
  judgeStartedAt: 0,
  judgeElapsed: 0,
  judgePaused: false,
  judgeTimer: null,
  judgeRemaining: 30,
  lastFocus: null,
};

const i18n = {
  en: {
    locale: 'en-IN', speech: 'en-IN', run: 'Find my safest better sale', running: 'Running 500 scenarios…',
    extract: 'Extract fields from sentence →', judge: 'Run Judge Mode', evidenceOpen: 'Open evidence drawer', evidenceClose: 'Close evidence drawer',
    expected: 'Expected after all costs', uplift: (value) => `${value} more than selling locally today`, fallback: 'Local sale returned by the safety gate',
    route: (distance, minutes, quantity) => `${distance} km · about ${minutes} minutes · take ${quantity} quintals`,
    reason: (day) => `Fasal gives up a little average upside to protect the conservative outcome for this ${day}-day decision.`,
    speak: (r) => `Recommended. ${r.action.sale_window}. Take ${r.action.quantity_quintal} quintals to ${r.action.market_name}. Expected after all costs is ${Math.round(r.economics.expected_net_inr)} rupees, about ${Math.round(r.expected_uplift_inr)} rupees more than selling locally today. The conservative bad-case amount is ${Math.round(r.economics.p10_net_inr)} rupees. Confirm the market is open before leaving.`,
  },
  hi: {
    locale: 'hi-IN', speech: 'hi-IN', run: 'सबसे सुरक्षित बेहतर बिक्री खोजें', running: '500 परिदृश्य जाँचे जा रहे हैं…',
    extract: 'वाक्य से जानकारी निकालें →', judge: 'जज मोड चलाएँ', evidenceOpen: 'तकनीकी प्रमाण खोलें', evidenceClose: 'तकनीकी प्रमाण बंद करें',
    expected: 'सभी लागत के बाद अपेक्षित राशि', uplift: (value) => `आज स्थानीय बिक्री से ${value} अधिक`, fallback: 'सुरक्षा जाँच ने स्थानीय बिक्री चुनी',
    route: (distance, minutes, quantity) => `${distance} किमी · लगभग ${minutes} मिनट · ${quantity} क्विंटल ले जाएँ`,
    reason: (day) => `Fasal ${day} दिन के निर्णय में खराब स्थिति की राशि बचाने के लिए थोड़ी औसत बढ़त छोड़ता है।`,
    speak: (r) => `सिफारिश। ${r.action.sale_window}। ${r.action.quantity_quintal} क्विंटल ${r.action.market_name} ले जाएँ। सभी लागत के बाद अपेक्षित राशि ${Math.round(r.economics.expected_net_inr)} रुपये है। खराब स्थिति की सुरक्षित राशि ${Math.round(r.economics.p10_net_inr)} रुपये है। निकलने से पहले मंडी खुली होने की पुष्टि करें।`,
  },
  kn: {
    locale: 'kn-IN', speech: 'kn-IN', run: 'ನನ್ನ ಸುರಕ್ಷಿತ ಉತ್ತಮ ಮಾರಾಟ ಹುಡುಕಿ', running: '500 ಸನ್ನಿವೇಶಗಳನ್ನು ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ…',
    extract: 'ವಾಕ್ಯದಿಂದ ವಿವರಗಳನ್ನು ತೆಗೆಯಿರಿ →', judge: 'ಜಡ್ಜ್ ಮೋಡ್ ಚಾಲನೆ', evidenceOpen: 'ತಾಂತ್ರಿಕ ಸಾಕ್ಷ್ಯ ತೆರೆಯಿರಿ', evidenceClose: 'ತಾಂತ್ರಿಕ ಸಾಕ್ಷ್ಯ ಮುಚ್ಚಿರಿ',
    expected: 'ಎಲ್ಲ ವೆಚ್ಚಗಳ ನಂತರ ನಿರೀಕ್ಷಿತ ಮೊತ್ತ', uplift: (value) => `ಇಂದಿನ ಸ್ಥಳೀಯ ಮಾರಾಟಕ್ಕಿಂತ ${value} ಹೆಚ್ಚು`, fallback: 'ಸುರಕ್ಷತಾ ಪರಿಶೀಲನೆ ಸ್ಥಳೀಯ ಮಾರಾಟವನ್ನು ಆಯ್ಕೆ ಮಾಡಿದೆ',
    route: (distance, minutes, quantity) => `${distance} ಕಿಮೀ · ಸುಮಾರು ${minutes} ನಿಮಿಷ · ${quantity} ಕ್ವಿಂಟಲ್ ತೆಗೆದುಕೊಂಡು ಹೋಗಿ`,
    reason: (day) => `${day} ದಿನದ ನಿರ್ಧಾರದಲ್ಲಿ ಕೆಟ್ಟ ಪರಿಸ್ಥಿತಿಯ ಮೊತ್ತವನ್ನು ರಕ್ಷಿಸಲು Fasal ಸ್ವಲ್ಪ ಸರಾಸರಿ ಲಾಭವನ್ನು ಬಿಟ್ಟುಕೊಡುತ್ತದೆ.`,
    speak: (r) => `ಶಿಫಾರಸು. ${r.action.sale_window}. ${r.action.quantity_quintal} ಕ್ವಿಂಟಲ್ ಅನ್ನು ${r.action.market_name} ಗೆ ತೆಗೆದುಕೊಂಡು ಹೋಗಿ. ಎಲ್ಲ ವೆಚ್ಚಗಳ ನಂತರ ನಿರೀಕ್ಷಿತ ಮೊತ್ತ ${Math.round(r.economics.expected_net_inr)} ರೂಪಾಯಿ. ಸಂಯಮಿತ ಕೆಟ್ಟ ಪರಿಸ್ಥಿತಿಯ ಮೊತ್ತ ${Math.round(r.economics.p10_net_inr)} ರೂಪಾಯಿ. ಹೊರಡುವ ಮೊದಲು ಮಾರುಕಟ್ಟೆ ತೆರೆದಿದೆಯೇ ದೃಢಪಡಿಸಿ.`,
  },
};

const text = () => i18n[state.language] || i18n.en;
const inr = (value, decimals = 0) => new Intl.NumberFormat(text().locale, {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: decimals,
  minimumFractionDigits: decimals,
}).format(Number(value || 0));

const signedInr = (value) => `${Number(value) >= 0 ? '+' : '−'}${inr(Math.abs(Number(value || 0)))}`;
const escapeHtml = (value) => String(value).replace(/[&<>'"]/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));

function showToast(message) {
  const toast = $('#toast');
  toast.textContent = message;
  toast.classList.add('show');
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove('show'), 2800);
}

function applyLanguage(language) {
  state.language = i18n[language] ? language : 'en';
  document.documentElement.lang = state.language;
  $('#language-select').value = state.language;
  $('#recommend-button span').textContent = text().run;
  $('#extract-button').textContent = text().extract;
  $('#judge-mode-button').lastChild.textContent = ` ${text().judge}`;
  const drawerOpen = !$('#evidence-drawer').hidden;
  $('#evidence-button').textContent = drawerOpen ? text().evidenceClose : text().evidenceOpen;
  if (state.receipt) renderReceipt(state.receipt, {cached: !$('#offline-warning').hidden});
}

class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

function apiErrorMessage(payload, status) {
  if (typeof payload?.detail === 'string') return payload.detail;
  if (Array.isArray(payload?.detail)) {
    return payload.detail.map((item) => item.msg || 'Invalid input').join('; ');
  }
  return `Request failed (${status})`;
}

async function api(path, options = {}) {
  const headers = {...(options.headers || {})};
  if (options.body != null && !headers['Content-Type']) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(path, {...options, headers});
  } catch (_) {
    throw new ApiError('Network unavailable.', 0);
  }
  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json')
    ? await response.json().catch(() => ({}))
    : {};
  if (!response.ok) throw new ApiError(apiErrorMessage(payload, response.status), response.status);
  if (!contentType.includes('application/json')) throw new ApiError('Server returned an unexpected response.', response.status);
  return payload;
}

function requestPayload() {
  return {
    crop: 'tomato',
    variety: 'other',
    quantity_quintal: Number($('#quantity').value),
    origin: 'Kolar, Karnataka',
    harvest_time: new Date().toISOString(),
    cash_deadline_days: Number($('#deadline').value),
    max_distance_km: Number($('#distance').value),
    vehicle_capacity_quintal: 10,
    spoilage_rate_per_day: 0.045,
    risk_profile: $('#risk-profile').value,
    alpha: 0.9,
    min_probability_beat_baseline: 0.6,
    min_p10_uplift_inr: 0,
    min_expected_uplift_inr: 150,
    mode: 'replay',
    replay_id: 'kolar-tomato-demo-001',
    language: state.language,
  };
}

function setLoading(active) {
  $('#receipt-loading').hidden = !active;
  if (active) $('#receipt-error').hidden = true;
  $('#receipt').hidden = active || !state.receipt;
  $('#recommend-button').disabled = active;
  $('#recommend-button span').textContent = active ? text().running : text().run;
}

function showReceiptError(message) {
  const error = $('#receipt-error');
  error.querySelector('strong').textContent = 'Could not generate the decision';
  error.querySelector('span').textContent = message;
  error.hidden = false;
  $('#receipt').hidden = true;
}

function formatDate(value) {
  const date = new Date(value);
  return new Intl.DateTimeFormat(text().locale, {dateStyle: 'medium', timeStyle: 'short'}).format(date);
}

function renderBreakdown(receipt) {
  const values = [
    ['Better market price', receipt.decomposition.price_effect_inr, false],
    ['Expected spoilage', receipt.decomposition.spoilage_effect_inr, true],
    ['Additional transport', receipt.decomposition.transport_effect_inr, true],
    ['Commission difference', receipt.decomposition.commission_effect_inr, true],
    ['Handling and packing', receipt.decomposition.handling_effect_inr + receipt.decomposition.packing_effect_inr, true],
  ];
  const max = Math.max(...values.map(([, value]) => Math.abs(value)), 1);
  const root = $('#breakdown-list');
  root.innerHTML = '';
  values.forEach(([label, value]) => {
    const row = document.createElement('div');
    row.className = `breakdown-item ${Number(value) < 0 ? 'negative' : ''}`;
    row.innerHTML = `<div><span>${escapeHtml(label)}</span><div class="bar"><i style="width:${Math.max(4, Math.abs(value) / max * 100)}%"></i></div></div><b>${signedInr(value)}</b>`;
    root.appendChild(row);
  });
}

function renderComparison(receipt) {
  const root = $('#comparison-grid');
  root.innerHTML = '';
  receipt.comparisons.forEach((plan) => {
    const card = document.createElement('article');
    card.className = `plan-card ${plan.label === 'Fasal Safe' ? 'selected' : ''}`;
    const probability = Math.round(plan.probability_beat_baseline * 100);
    card.innerHTML = `
      ${plan.label === 'Fasal Safe' ? '<span class="plan-ribbon">RECOMMENDED</span>' : ''}
      <span class="plan-tag">${escapeHtml(plan.label)}</span>
      <h3>${escapeHtml(plan.action.market_name)}</h3>
      <p>${escapeHtml(plan.action.sale_window)} · ${plan.action.distance_km} km</p>
      <div class="plan-money"><strong>${inr(plan.expected_net_inr)}</strong><small>expected after costs</small></div>
      <div class="plan-stats">
        <div><small>Conservative bad case</small><b>${inr(plan.p10_net_inr)}</b></div>
        <div><small>Beat local</small><b>${probability}%</b></div>
      </div>`;
    root.appendChild(card);
  });
}

function renderEvidence(receipt) {
  $('#scenario-meta').textContent = `${receipt.provenance.scenario_count} correlated scenarios · seed ${receipt.provenance.scenario_seed}`;
  $('#candidate-meta').textContent = `${receipt.solver.feasible_candidate_count} of ${receipt.solver.candidate_count} feasible · safety ${receipt.risk.safety_gate_passed ? 'passed' : 'fallback'}`;
  const excluded = $('#excluded-list');
  excluded.innerHTML = '';
  const entries = Object.entries(receipt.solver.excluded_actions);
  if (!entries.length) {
    excluded.innerHTML = '<li>No actions excluded for this input</li>';
  } else {
    entries.forEach(([action, reasons]) => {
      const item = document.createElement('li');
      item.textContent = `${action}: ${reasons.join(', ')}`;
      excluded.appendChild(item);
    });
  }
  const provenance = $('#provenance-list');
  provenance.innerHTML = '';
  const rows = [
    ['Classification', receipt.provenance.evidence_classification],
    ['Replay', receipt.provenance.replay_id],
    ['Data hash', receipt.provenance.data_hash.slice(0, 18) + '…'],
    ['Model', receipt.provenance.model_version],
    ['Solver', receipt.provenance.solver_version],
    ['Receipt digest', receipt.receipt_digest.slice(0, 18) + '…'],
  ];
  rows.forEach(([term, value]) => {
    const wrapper = document.createElement('div');
    const dt = document.createElement('dt');
    const dd = document.createElement('dd');
    dt.textContent = term;
    dd.textContent = value;
    wrapper.append(dt, dd);
    provenance.appendChild(wrapper);
  });
  const highest = receipt.comparisons.find((plan) => plan.label === 'Highest expected revenue');
  const safe = receipt.comparisons.find((plan) => plan.label === 'Fasal Safe');
  const tradeoff = highest.expected_net_inr - safe.expected_net_inr;
  const protection = safe.lower_cvar_net_inr - highest.lower_cvar_net_inr;
  $('#evidence-risk-comparison').innerHTML = `<div class="risk-proof-row"><div><span>Expected-upside tradeoff</span><strong>${inr(tradeoff)}</strong></div><div><span>Lower-tail protection gained</span><strong>${signedInr(protection)}</strong></div><div><span>Risk-neutral plan</span><strong>${escapeHtml(highest.action.market_name)}</strong></div><div><span>Fasal Safe plan</span><strong>${escapeHtml(safe.action.market_name)}</strong></div></div>`;
  $('#receipt-digest').textContent = `SHA-256 ${receipt.receipt_digest}`;
  $('#evidence-status').textContent = receipt.provenance.claim_safe
    ? 'Validated historical evidence artifact.'
    : 'Synthetic engineering fixture. Historical and live impact claims are blocked.';
}

function renderReceipt(receipt, {cached = false} = {}) {
  state.receipt = receipt;
  try { localStorage.setItem('fasal:last-receipt', JSON.stringify(receipt)); } catch (_) { /* storage can be disabled */ }
  $('#classification').textContent = `${cached ? 'cached · ' : ''}${receipt.provenance.evidence_classification.replaceAll('_', ' ')}`;
  $('#offline-warning').hidden = !cached;
  $('#sale-window').textContent = receipt.action.sale_window;
  $('#market-name').textContent = receipt.action.market_name;
  $('#route-summary').textContent = text().route(receipt.action.distance_km, receipt.action.duration_minutes, receipt.action.quantity_quintal.toFixed(1));
  $('#hero-sale-window').textContent = receipt.action.sale_window;
  $('#hero-destination').textContent = receipt.action.market_name.replace(' APMC', '');
  $('#hero-destination-letter').textContent = receipt.action.market_name.slice(0, 1);
  $('#hero-quantity').textContent = `${receipt.action.quantity_quintal.toFixed(1)} q`;
  $('#expected-net').textContent = inr(receipt.economics.expected_net_inr);
  $('.money-main small').textContent = text().expected;
  $('#hero-net').textContent = inr(receipt.economics.expected_net_inr);
  $('#hero-uplift').textContent = `${signedInr(receipt.expected_uplift_inr)} vs local`;
  $('#uplift-text').textContent = receipt.expected_uplift_inr > 0
    ? text().uplift(inr(receipt.expected_uplift_inr))
    : text().fallback;
  $('#bad-case-net').textContent = inr(receipt.economics.p10_net_inr);
  $('#reconciled-uplift').textContent = inr(receipt.decomposition.total_uplift_inr);
  const probability = Math.round(receipt.risk.probability_beat_baseline * 100);
  $('#probability').textContent = `${probability}%`;
  $('#chance-ring').style.setProperty('--prob', probability);
  $('#freshness').textContent = formatDate(receipt.data_freshness.price_data_as_of);
  $('#safety-message p').textContent = receipt.status === 'safe_fallback'
    ? 'Prices are too uncertain to justify a trip. The safer choice is to sell locally today.'
    : text().reason(receipt.action.day);
  renderBreakdown(receipt);
  renderComparison(receipt);
  renderEvidence(receipt);
  $('#receipt-loading').hidden = true;
  $('#receipt').hidden = false;
}

async function recommend(event) {
  if (event) event.preventDefault();
  const form = $('#harvest-form');
  if (!form.reportValidity()) return;
  setLoading(true);
  try {
    const receipt = await api('/v1/recommendations', {method: 'POST', body: JSON.stringify(requestPayload())});
    renderReceipt(receipt);
    $('#receipt-error').hidden = true;
    showToast('Decision receipt generated by the risk-aware solver.');
  } catch (error) {
    let cached = null;
    if (error instanceof ApiError && error.status === 0) {
      try { cached = JSON.parse(localStorage.getItem('fasal:last-receipt')); } catch (_) { cached = null; }
    }
    if (cached) {
      renderReceipt(cached, {cached: true});
      showToast('Network unavailable. Showing the last saved Decision Receipt.');
    } else {
      state.receipt = null;
      showReceiptError(error.message);
      showToast(error.message);
    }
  } finally {
    setLoading(false);
  }
}

async function extractFields() {
  const status = $('#extract-status');
  status.textContent = 'Extracting structured constraints…';
  try {
    const result = await api('/v1/constraints/extract', {
      method: 'POST',
      body: JSON.stringify({transcript: $('#transcript').value, language: state.language}),
    });
    if (result.quantity_quintal != null) $('#quantity').value = result.quantity_quintal;
    if (result.cash_deadline_days != null) $('#deadline').value = result.cash_deadline_days;
    if (result.max_distance_km != null) $('#distance').value = result.max_distance_km;
    const cropNote = result.crop_supported ? 'Tomato recognized.' : result.crop ? `${result.crop} is not supported by this replay.` : 'Crop needs confirmation.';
    status.textContent = `${Math.round(result.confidence * 100)}% extraction confidence. ${cropNote} ${result.needs_confirmation.length ? `Confirm: ${result.needs_confirmation.join(', ')}.` : 'All required fields found.'}`;
    showToast('Sentence converted into validated fields.');
  } catch (error) {
    status.textContent = error.message;
  }
}

function setupVoice() {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const button = $('#voice-button');
  if (!Recognition) {
    button.addEventListener('click', () => showToast('Speech recognition is unavailable here. The transcript fallback is ready.'));
    return;
  }
  const recognition = new Recognition();
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  button.addEventListener('click', () => {
    recognition.lang = text().speech;
    try { recognition.start(); } catch (_) { showToast('Voice recognition is already active.'); }
  });
  recognition.addEventListener('start', () => {
    button.classList.add('listening');
    $('#extract-status').textContent = 'Listening…';
  });
  recognition.addEventListener('end', () => button.classList.remove('listening'));
  recognition.addEventListener('result', (event) => {
    $('#transcript').value = event.results[0][0].transcript;
    extractFields();
  });
  recognition.addEventListener('error', () => {
    button.classList.remove('listening');
    showToast('Voice input failed. Use the transcript fallback.');
  });
}

function speakReceipt() {
  if (!state.receipt || !('speechSynthesis' in window)) {
    showToast('Audio readout is unavailable.');
    return;
  }
  const r = state.receipt;
  const spoken = text().speak(r);
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(spoken);
  utterance.lang = text().speech;
  utterance.rate = 0.93;
  speechSynthesis.speak(utterance);
}

function exportReceipt() {
  if (!state.receipt) return;
  const blob = new Blob([JSON.stringify(state.receipt, null, 2)], {type: 'application/json'});
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `${state.receipt.recommendation_id}.json`;
  anchor.hidden = true;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function drawPolicyChart(backtest) {
  const canvas = $('#policy-chart');
  const ctx = canvas.getContext('2d');
  const ratio = Math.max(1, window.devicePixelRatio || 1);
  const bounds = canvas.getBoundingClientRect();
  canvas.width = Math.round(bounds.width * ratio);
  canvas.height = Math.round(bounds.height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const width = bounds.width;
  const height = bounds.height;
  ctx.clearRect(0, 0, width, height);

  const labels = ['B0 Local', 'B2 Forecast', 'B3 Costs', 'B4 Fasal', 'Oracle'];
  const keys = ['B0', 'B2', 'B3', 'B4', 'Oracle'];
  const values = keys.map((key) => backtest.policies[key].mean_net_inr);
  const max = Math.max(...values) * 1.12;
  const pad = {left: 42, right: 18, top: 18, bottom: 45};
  const chartW = width - pad.left - pad.right;
  const chartH = height - pad.top - pad.bottom;
  const gap = 15;
  const barW = (chartW - gap * (values.length - 1)) / values.length;

  ctx.strokeStyle = 'rgba(16,37,29,.13)';
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i += 1) {
    const y = pad.top + chartH * i / 4;
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(width - pad.right, y); ctx.stroke();
  }
  $('#policy-table-body').innerHTML = keys.map((key, index) => `<tr><th scope="row">${escapeHtml(labels[index])}</th><td>${inr(values[index])}</td></tr>`).join('');
  values.forEach((value, index) => {
    const x = pad.left + index * (barW + gap);
    const barH = value / max * chartH;
    const y = pad.top + chartH - barH;
    ctx.fillStyle = index === 3 ? '#143c2d' : index === 4 ? '#ef8f3c' : '#a9b8a8';
    ctx.beginPath();
    const radius = Math.min(10, barW / 4);
    if (typeof ctx.roundRect === 'function') {
      ctx.roundRect(x, y, barW, barH, [radius, radius, 2, 2]);
    } else {
      ctx.rect(x, y, barW, barH);
    }
    ctx.fill();
    ctx.fillStyle = '#10251d';
    ctx.font = '700 11px ui-sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText(inr(value), x + barW / 2, y - 7);
    ctx.fillStyle = '#607168';
    ctx.font = '700 10px ui-sans-serif';
    ctx.fillText(labels[index], x + barW / 2, height - 18);
  });
}

async function loadBacktest() {
  try {
    const backtest = await api('/v1/backtest/summary');
    state.backtest = backtest;
    const metrics = backtest.metrics;
    const items = $('#metric-strip').children;
    items[0].querySelector('strong').textContent = backtest.evaluation_days;
    items[1].querySelector('strong').textContent = `${Math.round(metrics.probability_better_than_baseline * 100)}%`;
    items[2].querySelector('strong').textContent = inr(metrics.median_uplift_inr);
    items[3].querySelector('strong').textContent = inr(metrics.mean_regret_vs_oracle_inr);
    $('#backtest-warning').textContent = backtest.warning;
    const forecast = backtest.forecast_evaluation;
    $('#calibration-status').textContent = forecast.calibration_warning
      || `Synthetic interval coverage ${Math.round(forecast.empirical_interval_coverage * 100)}% against an ${Math.round(forecast.target_interval_coverage * 100)}% target.`;
    drawPolicyChart(backtest);
  } catch (error) {
    $('#backtest-warning').textContent = error.message;
  }
}

const judgeDurations = [4, 4, 5, 5, 5, 4, 3];
const judgeSlides = [
  {
    title: 'One harvest. One urgent choice.',
    copy: () => 'The farmer has a ready tomato lot near Kolar and needs cash within the declared deadline. Local sale today is always preserved as the fallback.',
    visual: (r) => r ? `<div class="judge-stat"><div><span>Lot</span><strong>${r.action.quantity_quintal.toFixed(1)} q tomato</strong></div><div><span>Local expected net</span><strong>${inr(r.baseline.expected_net_inr)}</strong></div><div><span>Cash deadline</span><strong>${r.decision_inputs.cash_deadline_days} days</strong></div><div><span>Travel limit</span><strong>${r.decision_inputs.max_distance_km} km</strong></div></div>` : judgeLoading(),
  },
  {
    title: 'Messy words become confirmed constraints.',
    copy: () => 'The language layer can extract crop, quantity, origin, deadline and travel limit. It cannot choose a market or create a rupee value.',
    visual: (r) => r ? `<div class="judge-code">crop = ${escapeHtml(r.decision_inputs.crop)}<br>quantity = ${r.decision_inputs.quantity_quintal} quintals<br>origin = ${escapeHtml(r.decision_inputs.origin)}<br>deadline = ${r.decision_inputs.cash_deadline_days} days<br>risk = ${escapeHtml(r.decision_inputs.risk_profile)}</div>` : judgeLoading(),
  },
  {
    title: 'Hard constraints remove attractive mistakes.',
    copy: () => 'Market closure, distance, vehicle capacity and cash deadline are filters, not suggestions. Only feasible actions reach the optimizer.',
    visual: (r) => r ? `<div class="judge-stat"><div><span>All candidates</span><strong>${r.solver.candidate_count}</strong></div><div><span>Feasible</span><strong>${r.solver.feasible_candidate_count}</strong></div><div><span>Excluded</span><strong>${Object.keys(r.solver.excluded_actions).length}</strong></div><div><span>Scenario seed</span><strong>${r.provenance.scenario_seed}</strong></div></div>` : judgeLoading(),
  },
  {
    title: 'The highest average hides a weaker downside.',
    copy: (r) => r ? `${plan(r, 'Highest expected revenue').action.market_name} leads on average, but its lower-tail amount is weaker. Price alone would miss that exposure.` : 'Loading the receipt-backed risk-neutral comparison.',
    visual: (r) => r ? planVisual(plan(r, 'Highest expected revenue'), 'Risk-neutral') : judgeLoading(),
  },
  {
    title: 'Fasal protects the lower tail.',
    copy: (r) => r ? `${r.action.market_name} is the risk-aware action. The expected-upside tradeoff buys a stronger conservative outcome for the same farmer constraints.` : 'Loading the receipt-backed Fasal Safe action.',
    visual: (r) => r ? planVisual(plan(r, 'Fasal Safe'), 'Fasal Safe') : judgeLoading(),
  },
  {
    title: 'Every rupee becomes a Decision Receipt.',
    copy: () => 'Price effect, spoilage, transport, commission, handling and packing reconcile exactly. The canonical digest detects later numeric tampering.',
    visual: (r) => r ? `<div class="judge-stat"><div><span>Expected net</span><strong>${inr(r.economics.expected_net_inr)}</strong></div><div><span>Exact uplift</span><strong>${inr(r.decomposition.total_uplift_inr)}</strong></div><div><span>Reconciliation error</span><strong>${inr(r.decomposition.reconciliation_error_inr, 2)}</strong></div><div><span>Digest</span><strong>${r.receipt_digest.slice(0, 12)}…</strong></div></div>` : judgeLoading(),
  },
  {
    title: 'Honest evidence. Reliable fallback.',
    copy: () => 'The fixture is synthetic engineering evidence, not historical impact. The demo reproduces offline, Gemini is optional, and an unsafe choice falls back to local sale.',
    visual: (r) => `<div class="judge-stat"><div><span>Evidence</span><strong>${r?.provenance.claim_safe ? 'VALIDATED' : 'SYNTHETIC · CLAIM BLOCKED'}</strong></div><div><span>Replay</span><strong>${r ? 'READY' : 'LOADING'}</strong></div><div><span>Reproduce</span><strong>one command</strong></div><div><span>Fallback</span><strong>LOCAL SALE</strong></div></div>`,
  },
];

function judgeLoading() {
  return '<div class="judge-route"><span>Replay</span><b>→</b><span>Receipt loading</span></div>';
}

function plan(receipt, label) {
  return receipt.comparisons.find((item) => item.label === label);
}

function planVisual(item, label) {
  return `<div class="judge-stat"><div><span>${escapeHtml(label)}</span><strong>${escapeHtml(item.action.market_name)}</strong></div><div><span>Expected net</span><strong>${inr(item.expected_net_inr)}</strong></div><div><span>P10 net</span><strong>${inr(item.p10_net_inr)}</strong></div><div><span>Lower-tail CVaR</span><strong>${inr(item.lower_cvar_net_inr)}</strong></div></div>`;
}

function renderJudge(index) {
  state.judgeIndex = (index + judgeSlides.length) % judgeSlides.length;
  const slide = judgeSlides[state.judgeIndex];
  $('#judge-step').textContent = `${String(state.judgeIndex + 1).padStart(2, '0')} / ${String(judgeSlides.length).padStart(2, '0')}`;
  $('#judge-title').textContent = slide.title;
  $('#judge-copy').textContent = slide.copy(state.receipt);
  $('#judge-visual').innerHTML = slide.visual(state.receipt);
}

function judgeIndexForElapsed(elapsed) {
  let boundary = 0;
  for (let index = 0; index < judgeDurations.length; index += 1) {
    boundary += judgeDurations[index];
    if (elapsed < boundary) return index;
  }
  return judgeSlides.length - 1;
}

function tickJudge() {
  if (state.judgePaused) return;
  state.judgeElapsed = Math.min(30, (Date.now() - state.judgeStartedAt) / 1000);
  state.judgeRemaining = 30 - state.judgeElapsed;
  const nextIndex = judgeIndexForElapsed(state.judgeElapsed);
  if (nextIndex !== state.judgeIndex) renderJudge(nextIndex);
  $('#judge-progress').style.width = `${state.judgeElapsed / 30 * 100}%`;
  $('#judge-timer').textContent = `00:${String(Math.ceil(state.judgeRemaining)).padStart(2, '0')}`;
  if (state.judgeElapsed >= 30) pauseJudge();
}

function pauseJudge() {
  state.judgePaused = true;
  clearInterval(state.judgeTimer);
  state.judgeTimer = null;
  $('#judge-pause').textContent = 'Resume';
  $('#judge-pause').setAttribute('aria-label', 'Resume Judge Mode');
}

function resumeJudge() {
  state.judgePaused = false;
  state.judgeStartedAt = Date.now() - state.judgeElapsed * 1000;
  $('#judge-pause').textContent = 'Pause';
  $('#judge-pause').setAttribute('aria-label', 'Pause Judge Mode');
  clearInterval(state.judgeTimer);
  state.judgeTimer = setInterval(tickJudge, 120);
}

function restartJudge() {
  state.judgeElapsed = 0;
  state.judgeRemaining = 30;
  state.judgeStartedAt = Date.now();
  renderJudge(0);
  $('#judge-progress').style.width = '0%';
  $('#judge-timer').textContent = '00:30';
  if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) resumeJudge();
}

function closeJudge() {
  clearInterval(state.judgeTimer);
  state.judgeTimer = null;
  $('#judge-overlay').hidden = true;
  $('#judge-mode-button').setAttribute('aria-expanded', 'false');
  document.body.style.overflow = '';
  state.lastFocus?.focus();
}

function openJudge() {
  state.lastFocus = document.activeElement;
  $('#judge-overlay').hidden = false;
  $('#judge-mode-button').setAttribute('aria-expanded', 'true');
  document.body.style.overflow = 'hidden';
  state.judgeIndex = 0;
  restartJudge();
  $('#judge-close').focus();
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    pauseJudge();
    $('#judge-timer').textContent = 'STEP';
  }
}

function setupInteractions() {
  $('#harvest-form').addEventListener('submit', recommend);
  $('#extract-button').addEventListener('click', extractFields);
  $('#speak-button').addEventListener('click', speakReceipt);
  $('#download-button').addEventListener('click', exportReceipt);
  $('#compare-button').addEventListener('click', () => {
    $('#comparison-section').hidden = false;
    $('#comparison-section').scrollIntoView({behavior: 'smooth'});
  });
  $('#evidence-button').addEventListener('click', () => {
    const drawer = $('#evidence-drawer');
    drawer.hidden = !drawer.hidden;
    $('#evidence-button').setAttribute('aria-expanded', String(!drawer.hidden));
    $('#evidence-button').textContent = drawer.hidden ? text().evidenceOpen : text().evidenceClose;
  });
  $('#language-select').addEventListener('change', (event) => applyLanguage(event.target.value));
  $('#judge-mode-button').addEventListener('click', openJudge);
  $('#judge-close').addEventListener('click', closeJudge);
  $('#judge-prev').addEventListener('click', () => { pauseJudge(); renderJudge(state.judgeIndex - 1); });
  $('#judge-next').addEventListener('click', () => { pauseJudge(); renderJudge(state.judgeIndex + 1); });
  $('#judge-pause').addEventListener('click', () => state.judgePaused ? resumeJudge() : pauseJudge());
  $('#judge-restart').addEventListener('click', restartJudge);
  $('#judge-skip').addEventListener('click', () => {
    pauseJudge();
    state.judgeElapsed = 30;
    state.judgeRemaining = 0;
    renderJudge(judgeSlides.length - 1);
    $('#judge-progress').style.width = '100%';
    $('#judge-timer').textContent = '00:00';
  });
  window.addEventListener('keydown', (event) => {
    const overlay = $('#judge-overlay');
    if (event.key === 'Escape' && !overlay.hidden) closeJudge();
    if (event.key === 'Tab' && !overlay.hidden) {
      const focusable = [...overlay.querySelectorAll('button:not([disabled]), [href], [tabindex]:not([tabindex="-1"])')];
      const first = focusable[0];
      const last = focusable.at(-1);
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  });
  let resizeTimer;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => state.backtest && drawPolicyChart(state.backtest), 180);
  });
}

function setupReveal() {
  if (!('IntersectionObserver' in window)) {
    $$('.reveal').forEach((element) => element.classList.add('visible'));
    return;
  }
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) entry.target.classList.add('visible');
    });
  }, {threshold: 0.08});
  $$('.reveal').forEach((element) => observer.observe(element));
}

async function boot() {
  setupInteractions();
  setupVoice();
  setupReveal();
  applyLanguage('en');
  try {
    const health = await api('/health');
    $('#system-status').innerHTML = `<i></i> ${health.replay_ready ? 'Replay ready' : 'System limited'}`;
  } catch {
    $('#system-status').textContent = 'API unavailable';
  }
  await Promise.all([recommend(), loadBacktest()]);
}

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/static/sw.js').catch(() => {}));
}

document.addEventListener('DOMContentLoaded', boot);
