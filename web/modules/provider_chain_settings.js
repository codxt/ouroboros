import { apiClient } from './api_client.js';
import { escapeHtmlAttr as escapeHtml } from './utils.js';

const ROLES = ['main', 'code', 'light'];
const ROLE_SENTINELS = {
    main: 'provider-chain::main',
    code: 'provider-chain::code',
    light: 'provider-chain::light',
};
const MODEL_TESTS = ['exact', 'json', 'review'];
const BLANK_PROVIDER = {
    label: 'New Provider',
    base_url: '',
    api_key_env: '',
    api_key: '',
    models: { main: '', code: '', light: '' },
    cost_model: 'metered',
    enabled: false,
};

let state = {
    provider_chain: [],
    source: 'empty',
    path: '',
    editable: true,
    dirty: false,
    labProvider: '',
    labModels: [],
    labResults: [],
};
let onStatus = () => {};

function byId(id) {
    return document.getElementById(id);
}

function providerClone(provider = {}) {
    return {
        ...BLANK_PROVIDER,
        ...provider,
        models: { ...BLANK_PROVIDER.models, ...(provider.models || {}) },
        enabled: Boolean(provider.enabled),
    };
}

function enabledProviders() {
    return state.provider_chain.filter((provider) => provider.enabled !== false);
}

function setProviderStatus(index, text, tone = 'muted') {
    const el = byId(`provider-chain-status-${index}`);
    if (!el) return;
    el.textContent = text || '';
    el.dataset.tone = tone;
}

function setLabStatus(text, tone = 'muted') {
    const el = byId('provider-model-lab-status');
    if (!el) return;
    el.textContent = text || '';
    el.dataset.tone = tone;
}

function setDirty(next = true) {
    state.dirty = Boolean(next);
    const marker = byId('provider-chain-dirty');
    if (marker) marker.hidden = !state.dirty;
}

function sourceLabel(source) {
    return ({
        env_json: 'OUROBOROS_PROVIDER_CHAIN_JSON',
        file: 'providers.json',
        default_env_fallback: 'environment defaults',
        empty: 'empty',
    })[source] || source || 'unknown';
}

function providerRow(provider, index) {
    const disabled = state.editable ? '' : ' disabled';
    const models = provider.models || {};
    return `
        <article class="provider-chain-row" data-provider-index="${index}">
            <div class="provider-chain-row-head">
                <label class="provider-chain-enabled">
                    <input type="checkbox" data-pc-field="enabled"${provider.enabled ? ' checked' : ''}${disabled}>
                    <span>Enabled</span>
                </label>
                <div class="provider-chain-row-actions">
                    <button type="button" class="settings-ghost-btn" data-pc-move="up"${index === 0 || !state.editable ? ' disabled' : ''}>Up</button>
                    <button type="button" class="settings-ghost-btn" data-pc-move="down"${index === state.provider_chain.length - 1 || !state.editable ? ' disabled' : ''}>Down</button>
                    <button type="button" class="settings-ghost-btn" data-pc-delete${disabled}>Delete</button>
                </div>
            </div>
            <div class="provider-chain-grid">
                <label class="form-field"><span>Label</span><input data-pc-field="label" value="${escapeHtml(provider.label || '')}"${disabled}></label>
                <label class="form-field"><span>Base URL</span><input data-pc-field="base_url" value="${escapeHtml(provider.base_url || '')}" placeholder="https://provider.example/v1"${disabled}></label>
                <label class="form-field"><span>API Key Env</span><input data-pc-field="api_key_env" value="${escapeHtml(provider.api_key_env || '')}" placeholder="PROVIDER_API_KEY"${disabled}></label>
                <label class="form-field"><span>Stored API Key</span><input data-pc-field="api_key" type="password" value="${escapeHtml(provider.api_key || '')}" placeholder="Optional; prefer env vars"${disabled}></label>
                <label class="form-field"><span>Main Model</span><input data-pc-model="main" value="${escapeHtml(models.main || '')}" placeholder="${ROLE_SENTINELS.main}"${disabled}></label>
                <label class="form-field"><span>Code Model</span><input data-pc-model="code" value="${escapeHtml(models.code || '')}" placeholder="${ROLE_SENTINELS.code}"${disabled}></label>
                <label class="form-field"><span>Light Model</span><input data-pc-model="light" value="${escapeHtml(models.light || '')}" placeholder="${ROLE_SENTINELS.light}"${disabled}></label>
                <label class="form-field"><span>Cost Model</span><input data-pc-field="cost_model" value="${escapeHtml(provider.cost_model || '')}" placeholder="metered"${disabled}></label>
            </div>
            <div class="provider-chain-test-row">
                ${ROLES.map((role) => `<button type="button" class="settings-ghost-btn" data-pc-test="${role}">Test ${role}</button>`).join('')}
                <span id="provider-chain-status-${index}" class="settings-inline-status"></span>
            </div>
        </article>
    `;
}

function labResultsRows() {
    if (!state.labResults.length) {
        return '<tr><td colspan="8" class="muted">No model tests yet.</td></tr>';
    }
    return state.labResults.map((row, index) => {
        const test = (name) => (row.tests || []).find((item) => item.name === name);
        const status = row.ok ? 'pass' : 'fail';
        return `
            <tr data-model-result="${index}">
                <td><code>${escapeHtml(row.model || '')}</code></td>
                <td data-status="${status}">${row.ok ? 'Pass' : 'Fail'}</td>
                <td>${Number(row.latency_ms || 0)} ms</td>
                <td>${test('exact')?.ok ? 'Pass' : 'Fail'}</td>
                <td>${test('json')?.ok ? 'Pass' : 'Fail'}</td>
                <td>${test('review')?.ok ? 'Pass' : 'Fail'}</td>
                <td>${escapeHtml(row.error || '')}</td>
                <td class="provider-model-lab-actions">
                    <button type="button" class="settings-ghost-btn" data-lab-promote="main">Set as Main</button>
                    <button type="button" class="settings-ghost-btn" data-lab-promote="code">Set as Code</button>
                    <button type="button" class="settings-ghost-btn" data-lab-promote="light">Set as Light</button>
                    <button type="button" class="settings-ghost-btn" data-lab-promote="all">Set as All</button>
                    ${row.ok ? '' : '<button type="button" class="settings-ghost-btn" data-lab-disable>Disable Provider</button>'}
                </td>
            </tr>
        `;
    }).join('');
}

function renderModelLab() {
    const providers = enabledProviders();
    const selected = state.labProvider || providers[0]?.label || '';
    state.labProvider = selected;
    return `
        <section class="settings-card provider-model-lab-card">
            <div class="settings-card-head">
                <div>
                    <h3>NVIDIA Model Lab</h3>
                    <div class="settings-section-copy">
                        Test Provider Chain models directly and promote passing models into role slots.
                    </div>
                </div>
                <span id="provider-model-lab-status" class="settings-inline-status"></span>
            </div>
            <div class="provider-model-lab-controls">
                <label class="form-field">
                    <span>Provider</span>
                    <select id="provider-model-lab-provider">
                        ${providers.map((provider) => `<option value="${escapeHtml(provider.label)}"${provider.label === selected ? ' selected' : ''}>${escapeHtml(provider.label)}</option>`).join('')}
                    </select>
                </label>
                <label class="form-field">
                    <span>Model</span>
                    <input id="provider-model-lab-model" list="provider-model-lab-models" placeholder="nvidia/nemotron-3-ultra-550b-a55b">
                    <datalist id="provider-model-lab-models">
                        ${state.labModels.map((model) => `<option value="${escapeHtml(model)}"></option>`).join('')}
                    </datalist>
                </label>
                <label class="form-field compact-field">
                    <span>Timeout</span>
                    <input id="provider-model-lab-timeout" type="number" min="5" max="120" value="60">
                </label>
                <div class="provider-model-lab-buttons">
                    <button type="button" class="settings-ghost-btn" id="btn-provider-model-load">Load Models</button>
                    <button type="button" class="btn btn-default btn-sm" id="btn-provider-model-test">Test Model</button>
                </div>
            </div>
            <div class="provider-model-lab-table-wrap">
                <table class="provider-model-lab-table">
                    <thead>
                        <tr>
                            <th>Model</th>
                            <th>Status</th>
                            <th>Latency</th>
                            <th>Exact</th>
                            <th>JSON</th>
                            <th>Review</th>
                            <th>Error</th>
                            <th>Actions</th>
                        </tr>
                    </thead>
                    <tbody>${labResultsRows()}</tbody>
                </table>
            </div>
        </section>
    `;
}

function render() {
    const root = byId('provider-chain-settings');
    if (!root) return;
    const readOnly = !state.editable;
    root.innerHTML = `
        <section class="settings-card provider-chain-card">
            <div class="settings-card-head">
                <div>
                    <h3>Provider Chain Mode</h3>
                    <div class="settings-section-copy">
                        Source: <code>${escapeHtml(sourceLabel(state.source))}</code>
                        ${state.path ? ` at <code>${escapeHtml(state.path)}</code>` : ''}
                    </div>
                </div>
                <div class="settings-toolbar provider-chain-toolbar">
                    <span id="provider-chain-dirty" class="settings-inline-status settings-unsaved-indicator" hidden>Unsaved changes</span>
                    <button type="button" class="settings-ghost-btn" id="btn-provider-chain-reload">Reload</button>
                    <button type="button" class="btn btn-default btn-sm" id="btn-provider-chain-add"${readOnly ? ' disabled' : ''}>Add provider</button>
                    <button type="button" class="btn btn-save btn-sm" id="btn-provider-chain-save"${readOnly ? ' disabled' : ''}>Save providers</button>
                </div>
            </div>
            <div class="settings-inline-note">Provider Chain Mode is active. Legacy provider fields are kept for upstream compatibility only.</div>
            ${readOnly ? '<div class="settings-inline-status" data-tone="warn">Provider chain is controlled by OUROBOROS_PROVIDER_CHAIN_JSON. Remove that env var to edit in UI.</div>' : ''}
            <div class="provider-chain-list">
                ${state.provider_chain.length
                    ? state.provider_chain.map(providerRow).join('')
                    : '<div class="muted">No providers configured.</div>'}
            </div>
            <div id="provider-chain-save-status" class="settings-inline-status"></div>
        </section>
        ${renderModelLab()}
    `;
    setDirty(state.dirty);
}

function collectFromDom() {
    const rows = Array.from(document.querySelectorAll('[data-provider-index]'));
    return rows.map((row) => {
        const field = (name) => row.querySelector(`[data-pc-field="${name}"]`);
        const model = (role) => row.querySelector(`[data-pc-model="${role}"]`);
        return {
            label: field('label')?.value?.trim() || '',
            base_url: field('base_url')?.value?.trim() || '',
            api_key_env: field('api_key_env')?.value?.trim() || '',
            api_key: field('api_key')?.value || '',
            models: {
                main: model('main')?.value?.trim() || '',
                code: model('code')?.value?.trim() || '',
                light: model('light')?.value?.trim() || '',
            },
            cost_model: field('cost_model')?.value?.trim() || '',
            enabled: Boolean(field('enabled')?.checked),
        };
    });
}

async function loadProviderChain() {
    const payload = await apiClient.providerChain();
    state = {
        ...state,
        provider_chain: (payload.provider_chain || []).map(providerClone),
        source: payload.source || 'empty',
        path: payload.path || '',
        editable: payload.editable !== false,
        dirty: false,
    };
    if (!state.labProvider && state.provider_chain.length) {
        state.labProvider = enabledProviders()[0]?.label || state.provider_chain[0].label || '';
    }
    render();
}

async function saveProviderChain() {
    const status = byId('provider-chain-save-status');
    if (status) {
        status.textContent = 'Saving...';
        status.dataset.tone = 'muted';
    }
    try {
        const payload = await apiClient.saveProviderChain({ provider_chain: collectFromDom() });
        state = {
            ...state,
            provider_chain: (payload.provider_chain || []).map(providerClone),
            source: payload.source || 'file',
            path: payload.path || state.path,
            editable: payload.editable !== false,
            dirty: false,
        };
        render();
        const saved = byId('provider-chain-save-status');
        if (saved) {
            saved.textContent = 'Provider chain saved.';
            saved.dataset.tone = 'ok';
        }
        onStatus('Provider chain saved.', 'ok');
    } catch (error) {
        if (status) {
            status.textContent = error.message || String(error);
            status.dataset.tone = 'error';
        }
        onStatus(`Provider chain save failed: ${error.message || error}`, 'warn');
    }
}

async function testProvider(index, role) {
    const draft = collectFromDom();
    const provider = draft[index];
    if (!provider?.label) {
        setProviderStatus(index, 'Label is required before testing.', 'warn');
        return;
    }
    setProviderStatus(index, `Testing ${role}...`, 'muted');
    try {
        if (state.dirty && state.editable) {
            await apiClient.saveProviderChain({ provider_chain: draft });
            state.provider_chain = draft.map(providerClone);
            state.source = 'file';
            state.dirty = false;
            setDirty(false);
        }
        const result = await apiClient.testProviderChain({ label: provider.label, role });
        if (result.ok) {
            setProviderStatus(index, `${role} OK (${result.model}, ${result.latency_ms} ms)`, 'ok');
        } else {
            setProviderStatus(index, result.error || 'Provider test failed.', 'error');
        }
    } catch (error) {
        setProviderStatus(index, error.message || String(error), 'error');
    }
}

async function loadLabModels() {
    const label = byId('provider-model-lab-provider')?.value || state.labProvider;
    if (!label) {
        setLabStatus('Enable a provider first.', 'warn');
        return;
    }
    state.labProvider = label;
    setLabStatus('Loading models...', 'muted');
    try {
        const result = await apiClient.providerChainModels({ label });
        state.labModels = result.models || [];
        render();
        setLabStatus(result.ok ? `Loaded ${state.labModels.length} models.` : (result.error || 'Using configured models.'), result.ok ? 'ok' : 'warn');
    } catch (error) {
        setLabStatus(error.message || String(error), 'error');
    }
}

async function testLabModel() {
    const label = byId('provider-model-lab-provider')?.value || state.labProvider;
    const model = byId('provider-model-lab-model')?.value?.trim() || '';
    const timeout = Number(byId('provider-model-lab-timeout')?.value || 60);
    if (!label || !model) {
        setLabStatus('Provider and model are required.', 'warn');
        return;
    }
    state.labProvider = label;
    setLabStatus('Testing model...', 'muted');
    try {
        const result = await apiClient.testProviderChainModel({
            label,
            model,
            tests: MODEL_TESTS,
            timeout_sec: timeout,
        });
        state.labResults = [result, ...state.labResults.filter((row) => row.model !== model)].slice(0, 20);
        render();
        setLabStatus(result.ok ? 'Model test passed.' : 'Model test failed.', result.ok ? 'ok' : 'error');
    } catch (error) {
        setLabStatus(error.message || String(error), 'error');
    }
}

async function promoteLabModel(index, targetRole) {
    const result = state.labResults[index];
    const label = byId('provider-model-lab-provider')?.value || state.labProvider;
    if (!result?.model || !label) return;
    const roles = targetRole === 'all' ? ROLES : [targetRole];
    setLabStatus(`Promoting ${result.model}...`, 'muted');
    try {
        const payload = await apiClient.promoteProviderChainModel({ label, model: result.model, roles });
        state.provider_chain = (payload.provider_chain || state.provider_chain).map(providerClone);
        state.source = payload.source || 'file';
        state.path = payload.path || state.path;
        state.editable = payload.editable !== false;
        state.dirty = false;
        render();
        setLabStatus(`Promoted model to ${roles.join(', ')}.`, 'ok');
    } catch (error) {
        setLabStatus(error.message || String(error), 'error');
    }
}

async function disableLabProvider() {
    const label = byId('provider-model-lab-provider')?.value || state.labProvider;
    if (!label || !state.editable) return;
    const draft = collectFromDom().map((provider) => provider.label === label ? { ...provider, enabled: false } : provider);
    state.provider_chain = draft.map(providerClone);
    state.dirty = true;
    render();
    setLabStatus('Provider disabled locally. Save providers to persist.', 'warn');
}

export function initProviderChainSettings({ setStatus } = {}) {
    onStatus = typeof setStatus === 'function' ? setStatus : (() => {});
    loadProviderChain().catch((error) => {
        const root = byId('provider-chain-settings');
        if (root) {
            root.innerHTML = `<section class="settings-card"><h3>Provider Chain</h3><div class="settings-inline-status" data-tone="error">${escapeHtml(error.message || String(error))}</div></section>`;
        }
    });

    document.addEventListener('input', (event) => {
        if (!(event.target instanceof Element) || !event.target.closest('#provider-chain-settings')) return;
        if (event.target.closest('.provider-model-lab-card')) return;
        setDirty(true);
    });
    document.addEventListener('change', (event) => {
        if (!(event.target instanceof Element) || !event.target.closest('#provider-chain-settings')) return;
        if (event.target.id === 'provider-model-lab-provider') {
            state.labProvider = event.target.value;
            state.labModels = [];
            render();
            return;
        }
        if (event.target.closest('.provider-model-lab-card')) return;
        setDirty(true);
    });
    document.addEventListener('click', (event) => {
        const target = event.target instanceof Element ? event.target : null;
        if (!target || !target.closest('#provider-chain-settings')) return;
        if (target.closest('#btn-provider-model-load')) {
            loadLabModels();
            return;
        }
        if (target.closest('#btn-provider-model-test')) {
            testLabModel();
            return;
        }
        const resultRow = target.closest('[data-model-result]');
        if (resultRow) {
            const index = Number(resultRow.dataset.modelResult);
            const promote = target.closest('[data-lab-promote]')?.dataset?.labPromote;
            if (promote) {
                promoteLabModel(index, promote);
                return;
            }
            if (target.closest('[data-lab-disable]')) {
                disableLabProvider();
                return;
            }
        }
        const add = target.closest('#btn-provider-chain-add');
        if (add) {
            state.provider_chain.push(providerClone({ ...BLANK_PROVIDER, label: `Provider ${state.provider_chain.length + 1}` }));
            state.dirty = true;
            render();
            return;
        }
        if (target.closest('#btn-provider-chain-reload')) {
            loadProviderChain().then(() => onStatus('Provider chain reloaded.', 'ok')).catch((error) => onStatus(error.message || String(error), 'warn'));
            return;
        }
        if (target.closest('#btn-provider-chain-save')) {
            saveProviderChain();
            return;
        }
        const row = target.closest('[data-provider-index]');
        if (!row) return;
        const index = Number(row.dataset.providerIndex);
        const move = target.closest('[data-pc-move]')?.dataset?.pcMove;
        if (move) {
            const draft = collectFromDom().map(providerClone);
            const other = move === 'up' ? index - 1 : index + 1;
            if (other >= 0 && other < draft.length) {
                [draft[index], draft[other]] = [draft[other], draft[index]];
                state.provider_chain = draft;
                state.dirty = true;
                render();
            }
            return;
        }
        if (target.closest('[data-pc-delete]')) {
            state.provider_chain = collectFromDom().filter((_, i) => i !== index).map(providerClone);
            state.dirty = true;
            render();
            return;
        }
        const role = target.closest('[data-pc-test]')?.dataset?.pcTest;
        if (role) {
            testProvider(index, role);
        }
    });
}
