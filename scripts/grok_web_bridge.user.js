// ==UserScript==
// @name         GhostWriter AI - Grok Web Bridge (Auto Text Generator)
// @namespace    https://github.com/naz-ahtamir/ghost_writer
// @version      1.0.0
// @description  Menghubungkan GhostWriter AI langsung ke Web Grok (grok.com & x.com/i/grok) secara gratis tanpa API Key.
// @author       GhostWriter AI
// @match        https://grok.com/*
// @match        https://*.grok.com/*
// @match        https://x.com/i/grok*
// @match        https://twitter.com/i/grok*
// @match        https://openrouter.ai/chat*
// @match        https://openrouter.ai/*
// @match        https://perchance.org/*
// @match        https://*.perchance.org/*
// @match        https://*.perchance-ai.com/*
// @match        *://*.perchance.org/*
// @grant        GM_xmlhttpRequest
// @connect      127.0.0.1
// @connect      localhost
// @run-at       document-idle
// ==/UserScript==

(function () {
    'use strict';

    const DEFAULT_PORT = 8788;
    let bridgePort = Number(localStorage.getItem('gw_bridge_port')) || DEFAULT_PORT;
    let isPaused = false;
    let isBusy = false;
    let forceSendRequested = false;
    let currentTaskId = null;

    function getBaseUrl() {
        return `http://127.0.0.1:${bridgePort}`;
    }

    // Cross-origin request wrapper supporting both Tampermonkey GM_xmlhttpRequest and standard fetch
    function bridgeRequest(method, path, bodyObj = null) {
        const url = `${getBaseUrl()}${path}`;
        return new Promise((resolve, reject) => {
            if (typeof GM_xmlhttpRequest === 'function') {
                GM_xmlhttpRequest({
                    method: method,
                    url: url,
                    headers: { 'Content-Type': 'application/json' },
                    data: bodyObj ? JSON.stringify(bodyObj) : undefined,
                    timeout: 8000,
                    onload: (res) => {
                        try {
                            resolve(JSON.parse(res.responseText));
                        } catch (err) {
                            reject(err);
                        }
                    },
                    onerror: (err) => reject(err),
                    ontimeout: () => reject(new Error('timeout')),
                });
            } else {
                fetch(url, {
                    method: method,
                    headers: { 'Content-Type': 'application/json' },
                    body: bodyObj ? JSON.stringify(bodyObj) : undefined,
                })
                    .then((r) => r.json())
                    .then(resolve)
                    .catch(reject);
            }
        });
    }

    // UI Status Widget on grok.com
    function createStatusWidget() {
        if (document.getElementById('gw-bridge-widget')) return;
        const box = document.createElement('div');
        box.id = 'gw-bridge-widget';
        box.style.cssText = [
            'position:fixed',
            'bottom:18px',
            'right:18px',
            'z-index:999999',
            'background:rgba(15, 23, 42, 0.94)',
            'color:#e2e8f0',
            'border:1px solid #38bdf8',
            'border-radius:12px',
            'padding:10px 14px',
            'font-family:system-ui,-apple-system,sans-serif',
            'font-size:12px',
            'box-shadow:0 8px 24px rgba(0,0,0,0.45)',
            'display:flex',
            'align-items:center',
            'gap:10px',
            'backdrop-filter:blur(8px)',
        ].join(';');

        const dot = document.createElement('span');
        dot.id = 'gw-bridge-dot';
        dot.style.cssText = 'width:10px;height:10px;border-radius:50%;background:#f59e0b;display:inline-block;';

        const label = document.createElement('span');
        label.id = 'gw-bridge-label';
        label.textContent = `GhostWriter Bridge (:${bridgePort})`;

        const toggleBtn = document.createElement('button');
        toggleBtn.textContent = 'Pause';
        toggleBtn.style.cssText = [
            'background:#1e293b',
            'color:#94a3b8',
            'border:1px solid #475569',
            'border-radius:6px',
            'padding:3px 8px',
            'cursor:pointer',
            'font-size:11px',
        ].join(';');
        toggleBtn.onclick = () => {
            isPaused = !isPaused;
            toggleBtn.textContent = isPaused ? 'Resume' : 'Pause';
            updateStatus(isPaused ? 'Paused' : 'Menunggu Prompt...', isPaused ? '#64748b' : '#22c55e');
        };

        const forceBtn = document.createElement('button');
        forceBtn.id = 'gw-force-send-btn';
        forceBtn.textContent = 'Kirim Sekarang';
        forceBtn.style.cssText = [
            'background:#0284c7',
            'color:#ffffff',
            'border:1px solid #38bdf8',
            'border-radius:6px',
            'padding:3px 8px',
            'cursor:pointer',
            'font-size:11px',
            'display:none',
        ].join(';');
        forceBtn.onclick = () => {
            forceSendRequested = true;
            updateStatus('Mengambil jawaban terakhir...', '#38bdf8');
        };

        box.appendChild(dot);
        box.appendChild(label);
        box.appendChild(forceBtn);

        if (window.location.hostname.includes('openrouter.ai')) {
            const switchBtn = document.createElement('button');
            const isSao = window.location.href.includes('sao10k');
            switchBtn.textContent = isSao ? 'P1: Nous' : 'P2: Sao10k';
            switchBtn.style.cssText = [
                'background:#312e81',
                'color:#e0e7ff',
                'border:1px solid #6366f1',
                'border-radius:6px',
                'padding:3px 8px',
                'cursor:pointer',
                'font-size:11px',
            ].join(';');
            switchBtn.onclick = () => {
                const targetModel = isSao
                    ? 'nousresearch/hermes-4-405b'
                    : 'sao10k/l3.1-euryale-70b';
                window.location.href = `https://openrouter.ai/chat?models=${encodeURIComponent(targetModel)}`;
            };
            box.appendChild(switchBtn);
        }

        box.appendChild(toggleBtn);
        document.body.appendChild(box);
    }

    function updateStatus(text, color = '#22c55e') {
        createStatusWidget();
        const dot = document.getElementById('gw-bridge-dot');
        const label = document.getElementById('gw-bridge-label');
        const forceBtn = document.getElementById('gw-force-send-btn');
        if (dot) dot.style.background = color;
        if (label) label.textContent = `👻 ${text}`;
        if (forceBtn) forceBtn.style.display = isBusy ? 'inline-block' : 'none';
    }

    // Locate Grok chat input element (supports both grok.com and x.com/i/grok)
    function findChatInput() {
        const selectors = [
            'textarea[aria-label]',
            'textarea[placeholder]',
            'form textarea',
            'textarea',
            'div[contenteditable="true"][role="textbox"]',
            'div.ProseMirror[contenteditable="true"]',
            'div[contenteditable="true"]',
        ];
        for (const sel of selectors) {
            const els = Array.from(document.querySelectorAll(sel));
            for (const el of els) {
                const rect = el.getBoundingClientRect();
                if (rect.width > 100 && rect.height > 20 && !el.disabled && !el.readOnly) {
                    return el;
                }
            }
        }
        return null;
    }

    // Locate Send button or submit trigger
    function findSendButton() {
        const btnSelectors = [
            'button[type="submit"]',
            'button[aria-label*="Send" i]',
            'button[aria-label*="Kirim" i]',
            'button[aria-label*="Ask" i]',
            'button[data-testid*="send" i]',
            'button[data-testid="grok-send-button"]',
        ];
        for (const sel of btnSelectors) {
            const btns = Array.from(document.querySelectorAll(sel));
            for (const btn of btns) {
                const rect = btn.getBoundingClientRect();
                if (rect.width > 16 && rect.height > 16 && !btn.disabled) {
                    return btn;
                }
            }
        }
        return null;
    }

    // Check if Grok is currently streaming / generating
    function isGrokGenerating() {
        const stopSelectors = [
            'button[aria-label*="Stop" i]',
            'button[aria-label*="Hentikan" i]',
            'button[data-testid*="stop" i]',
            'button[data-testid*="cancel" i]',
        ];
        for (const sel of stopSelectors) {
            const el = document.querySelector(sel);
            if (el && el.getBoundingClientRect().width > 10) {
                return true;
            }
        }
        return false;
    }

    // Extract clean message text excluding collapsed/expanded AI thinking/reasoning/plan blocks and UI buttons
    function extractCleanElementText(el) {
        try {
            const clone = el.cloneNode(true);
            const noiseSelectors = [
                'details',
                'summary',
                '[class*="thinking" i]',
                '[class*="reasoning" i]',
                '[class*="thought" i]',
                '[data-testid*="thinking" i]',
                '[data-testid*="reasoning" i]',
                '[data-testid*="thought" i]',
                'button',
            ];
            for (const nSel of noiseSelectors) {
                clone.querySelectorAll(nSel).forEach((n) => n.remove());
            }
            return (clone.innerText || clone.textContent || '').trim();
        } catch (_) {
            return (el.innerText || '').trim();
        }
    }

    // Collect all visible assistant message blocks in the conversation (filtering out user prompt echoes and outer wrappers)
    function getAssistantMessages(promptText = '') {
        const promptHead = (promptText || '').trim().slice(0, 60);
        const isEcho = (txt) => promptHead.length > 15 && txt.includes(promptHead);
        const candidates = [];

        // Prefer structured markdown/prose leaf containers first
        const proseEls = Array.from(
            document.querySelectorAll('.prose, .markdown, [class*="markdown-content" i], [data-message-author-role="assistant"]')
        ).filter((el) => !el.querySelector('.prose, [data-message-author-role="assistant"]'));

        for (const el of proseEls) {
            const txt = extractCleanElementText(el);
            if (txt.length > 0 && !isEcho(txt)) {
                candidates.push(txt);
            }
        }
        if (candidates.length > 0) return candidates;

        // Fallback: broader message containers
        const selectors = [
            '[data-testid*="message" i]',
            '[class*="markdown" i]',
            '[class*="message-bubble" i]',
            'div[dir="auto"]',
        ];
        for (const sel of selectors) {
            const els = Array.from(document.querySelectorAll(sel));
            for (const el of els) {
                const txt = extractCleanElementText(el);
                if (txt.length > 10 && !isEcho(txt)) {
                    candidates.push(txt);
                }
            }
            if (candidates.length > 0) break;
        }
        return candidates;
    }

    // Set text on React controlled textarea or contenteditable div
    function setInputText(inputEl, text) {
        inputEl.focus();
        if (inputEl.tagName.toLowerCase() === 'textarea' || inputEl.tagName.toLowerCase() === 'input') {
            const nativeSetter = Object.getOwnPropertyDescriptor(
                window.HTMLTextAreaElement.prototype,
                'value'
            )?.set;
            if (nativeSetter) {
                nativeSetter.call(inputEl, text);
            } else {
                inputEl.value = text;
            }
            inputEl.dispatchEvent(new Event('input', { bubbles: true }));
            inputEl.dispatchEvent(new Event('change', { bubbles: true }));
        } else {
            // contenteditable / ProseMirror
            inputEl.focus();
            document.execCommand('selectAll', false, null);
            document.execCommand('insertText', false, text);
            if ((inputEl.innerText || '').trim().length < 5) {
                inputEl.textContent = text;
                inputEl.dispatchEvent(new InputEvent('input', { bubbles: true, data: text }));
            }
        }
    }

    async function sleep(ms) {
        return new Promise((r) => setTimeout(r, ms));
    }

    async function postResultWithRetry(taskId, payloadObj) {
        try {
            localStorage.setItem('gw_last_result', JSON.stringify({ id: taskId, ...payloadObj, ts: Date.now() }));
        } catch (_) {}

        let lastErr = null;
        for (let i = 0; i < 5; i++) {
            try {
                await bridgeRequest('POST', '/result', { id: taskId, ...payloadObj });
                return true;
            } catch (err) {
                lastErr = err;
                try {
                    const r = await fetch(`${getBaseUrl()}/result`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ id: taskId, ...payloadObj }),
                    });
                    if (r.ok) return true;
                } catch (_) {}
                updateStatus(`Koneksi Termux terputus, coba kirim ulang (${i + 1}/5)...`, '#f59e0b');
                await sleep(1500);
            }
        }
        throw lastErr || new Error('Gagal mengirim hasil ke Termux setelah 5 percobaan.');
    }

    function looksLikeCompleteJson(text) {
        const cleaned = (text || '').replace(/```json|```/gi, '').trim();
        const firstBrace = cleaned.indexOf('{');
        const firstBracket = cleaned.indexOf('[');
        let start = -1;
        if (firstBrace !== -1 && (firstBracket === -1 || firstBrace < firstBracket)) start = firstBrace;
        else if (firstBracket !== -1) start = firstBracket;
        if (start === -1) return false;
        const sub = cleaned.slice(start);
        let depth = 0;
        let inStr = false;
        let esc = false;
        for (const ch of sub) {
            if (esc) { esc = false; continue; }
            if (ch === '\\') { esc = true; continue; }
            if (ch === '"') { inStr = !inStr; continue; }
            if (!inStr) {
                if (ch === '{' || ch === '[') depth += 1;
                else if (ch === '}' || ch === ']') depth -= 1;
                if (depth === 0) return true;
            }
        }
        return false;
    }

    async function submitPrompt(inputEl) {
        for (let attempt = 0; attempt < 4; attempt++) {
            const sendBtn = findSendButton();
            if (sendBtn) {
                sendBtn.click();
            } else {
                const form = inputEl.closest('form');
                if (form && typeof form.requestSubmit === 'function') {
                    form.requestSubmit();
                } else {
                    inputEl.dispatchEvent(
                        new KeyboardEvent('keydown', {
                            key: 'Enter',
                            code: 'Enter',
                            keyCode: 13,
                            which: 13,
                            bubbles: true,
                        })
                    );
                }
            }
            await sleep(500);
            const remaining = (inputEl.value !== undefined ? inputEl.value : inputEl.innerText) || '';
            if (remaining.trim().length === 0) {
                return true;
            }
        }
        return false;
    }

    async function tryStartNewChatIfNeeded(task, prevMsgCount, skipNewChat = false) {
        if (skipNewChat) return false;
        const bodyLow = (document.body?.innerText || '').toLowerCase();
        const hasDomMsgs = document.querySelectorAll('.prose, [data-message-author-role]').length >= 1;
        const hasMixedErr =
            bodyLow.includes('encrypted reasoning') ||
            bodyLow.includes('start a new conversation') ||
            bodyLow.includes('maximum context length') ||
            bodyLow.includes('invalid request:');
        if (prevMsgCount < 1 && !hasDomMsgs && !hasMixedErr) return false;

        const candidates = Array.from(document.querySelectorAll('button, [role="button"], a[href="/chat"], a[href^="/chat?"]'));
        for (const btn of candidates) {
            const txt = (
                btn.innerText ||
                btn.getAttribute('aria-label') ||
                btn.getAttribute('title') ||
                btn.getAttribute('data-testid') ||
                ''
            ).trim().toLowerCase();
            const href = (btn.getAttribute('href') || '').toLowerCase();
            if (
                txt === 'new chat' ||
                txt === 'new' ||
                txt.includes('new chat') ||
                txt.includes('new-chat') ||
                txt.includes('obrolan baru') ||
                href === '/chat'
            ) {
                const rect = btn.getBoundingClientRect();
                if (rect.width > 10 && rect.height > 10 && !btn.disabled) {
                    if (btn.tagName.toLowerCase() === 'a') {
                        try { sessionStorage.setItem('gw_pending_task', JSON.stringify(task)); } catch (_) {}
                    }
                    btn.click();
                    await sleep(900);
                    break;
                }
            }
        }

        // If DOM still has old messages on OpenRouter, force clean chat URL via sessionStorage handoff
        const stillHasMsgs = document.querySelectorAll('.prose, [data-message-author-role]').length >= 1;
        if (stillHasMsgs && window.location.hostname.includes('openrouter.ai')) {
            try {
                sessionStorage.setItem('gw_pending_task', JSON.stringify(task));
                const isSao = window.location.href.includes('sao10k');
                const model = isSao ? 'sao10k/l3.1-euryale-70b' : 'nousresearch/hermes-4-405b';
                window.location.href = `https://openrouter.ai/chat?models=${encodeURIComponent(model)}`;
                await sleep(5000);
            } catch (_) {}
        }
        return true;
    }

    function isProviderErrorText(text) {
        const low = (text || '').toLowerCase();
        return (
            low.includes('invalid request:') ||
            low.includes('maximum context length') ||
            low.includes('please reduce the length of the input prompt') ||
            low.includes('encrypted reasoning') ||
            low.includes('mixed history') ||
            low.includes('start a new conversation')
        );
    }

    async function executeTask(task, skipNewChat = false) {
        isBusy = true;
        forceSendRequested = false;
        currentTaskId = task.id;
        updateStatus(`Menulis Prompt #${task.id.slice(0, 6)}...`, '#38bdf8');

        try {
            let beforeMessages = getAssistantMessages(task.prompt);
            // Reset to a fresh chat thread if old history exists so 131k context never overflows
            if (await tryStartNewChatIfNeeded(task, beforeMessages.length, skipNewChat)) {
                beforeMessages = getAssistantMessages(task.prompt);
            }

            const inputEl = findChatInput();
            if (!inputEl) {
                throw new Error('Kotak input chat tidak ditemukan. Pastikan Anda sudah login di halaman chat.');
            }

            const prevCount = beforeMessages.length;
            const prevLastText = prevCount > 0 ? beforeMessages[prevCount - 1] : '';

            setInputText(inputEl, task.prompt);
            await sleep(400);
            await submitPrompt(inputEl);

            updateStatus('Menunggu Grok selesai menjawab...', '#a855f7');

            // Wait for response to start & stabilize, sending heartbeats every 8s
            let started = false;
            let lastSeenText = '';
            let stableTicks = 0;
            let lastHeartbeat = Date.now();
            const maxWaitMs = 720000; // 12 minutes max for long chapter generation
            const startTime = Date.now();

            await sleep(1500);

            while (Date.now() - startTime < maxWaitMs) {
                await sleep(1000);

                if (Date.now() - lastHeartbeat >= 8000) {
                    lastHeartbeat = Date.now();
                    bridgeRequest('POST', '/heartbeat', { id: task.id }).catch(() => {});
                }

                const generating = isGrokGenerating();
                const currentMessages = getAssistantMessages(task.prompt);
                const currCount = currentMessages.length;
                const latestText = currCount > 0 ? currentMessages[currCount - 1] : '';

                const isNewOrUpdated =
                    currCount > prevCount ||
                    (latestText && latestText !== prevLastText);

                if (generating || isNewOrUpdated) {
                    started = true;
                }

                if (started && latestText && latestText !== prevLastText) {
                    if (latestText === lastSeenText && !generating) {
                        stableTicks += 1;
                    } else {
                        stableTicks = 0;
                        lastSeenText = latestText;
                    }

                    updateStatus(`Menerima (${lastSeenText.length} huruf)...`, '#a855f7');

                    const jsonReady = !task.is_json || looksLikeCompleteJson(lastSeenText) || stableTicks >= 20;
                    if (stableTicks >= 8 && jsonReady && lastSeenText.trim().length > 0) {
                        break;
                    }
                }

                if (forceSendRequested) {
                    const fallbackText = latestText || lastSeenText;
                    if (fallbackText && fallbackText.trim().length > 0) {
                        lastSeenText = fallbackText;
                        break;
                    }
                    forceSendRequested = false;
                }
            }

            if (!lastSeenText || lastSeenText.trim().length === 0) {
                throw new Error('Waktu tunggu habis atau teks balasan AI tidak terdeteksi di halaman.');
            }
            if (isProviderErrorText(lastSeenText)) {
                throw new Error(`Model menolak karena batas konteks/request: ${lastSeenText.slice(0, 180)}`);
            }

            await postResultWithRetry(task.id, { content: lastSeenText.trim() });

            isBusy = false;
            forceSendRequested = false;
            updateStatus('Selesai! Menunggu tugas berikutnya...', '#22c55e');
        } catch (err) {
            isBusy = false;
            forceSendRequested = false;
            updateStatus(`Kendala: ${err.message}`, '#ef4444');
            try {
                await postResultWithRetry(task.id, { error: err.message || String(err) });
            } catch (_) {}
        } finally {
            isBusy = false;
            forceSendRequested = false;
            currentTaskId = null;
        }
    }

    function isPerchancePage() {
        return window.location.hostname.includes('perchance');
    }

    function findPerchanceInputs() {
        const textareas = Array.from(document.querySelectorAll('textarea, input[type="text"]')).filter((el) => {
            const r = el.getBoundingClientRect();
            return r.width > 80 && r.height > 18 && !el.disabled;
        });
        let promptEl = null;
        let negEl = null;
        for (const el of textareas) {
            const hint = ((el.placeholder || '') + ' ' + (el.id || '') + ' ' + (el.name || '') + ' ' + (el.getAttribute('aria-label') || '')).toLowerCase();
            if (hint.includes('negative') || hint.includes('anti') || hint.includes('exclude')) {
                if (!negEl) negEl = el;
            } else if (!promptEl) {
                promptEl = el;
            }
        }
        const genBtn = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"]')).find((b) => {
            const t = (b.innerText || b.value || b.id || b.getAttribute('aria-label') || '').trim().toLowerCase();
            const r = b.getBoundingClientRect();
            return r.width > 20 && r.height > 16 && !b.disabled && (t.includes('generate') || t.includes('create') || t.includes('buat'));
        }) || null;
        return { promptEl, negEl, genBtn };
    }

    function getPerchanceImages() {
        return Array.from(document.querySelectorAll('img')).filter((img) => {
            const src = (img.currentSrc || img.src || '').trim();
            if (!src || src.startsWith('data:image/svg')) return false;
            const w = img.naturalWidth || img.width || 0;
            const h = img.naturalHeight || img.height || 0;
            return w >= 128 && h >= 128;
        });
    }

    async function imageElementToBase64(img) {
        // 1. Try offscreen canvas first (works for same-origin, blob:, data:, or CORS-enabled images)
        try {
            const canvas = document.createElement('canvas');
            canvas.width = img.naturalWidth || img.width || 1024;
            canvas.height = img.naturalHeight || img.height || 576;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
            const dataUrl = canvas.toDataURL('image/jpeg', 0.92);
            if (dataUrl && dataUrl.length > 1000) return dataUrl;
        } catch (_) {}

        // 2. Fallback: fetch src as blob and convert via FileReader
        const src = img.currentSrc || img.src;
        if (src && src.startsWith('data:image')) return src;
        if (src) {
            const resp = await fetch(src);
            const blob = await resp.blob();
            return await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onloadend = () => resolve(reader.result);
                reader.onerror = reject;
                reader.readAsDataURL(blob);
            });
        }
        throw new Error('Tidak dapat membaca data gambar dari Perchance.');
    }

    async function postImageResultWithRetry(taskId, payloadObj) {
        let lastErr = null;
        for (let i = 0; i < 5; i++) {
            try {
                await bridgeRequest('POST', '/result_image', { id: taskId, ...payloadObj });
                return true;
            } catch (err) {
                lastErr = err;
                await sleep(1200);
            }
        }
        throw lastErr || new Error('Gagal mengirim gambar ke Termux.');
    }

    async function executePerchanceImageTask(task) {
        isBusy = true;
        forceSendRequested = false;
        currentTaskId = task.id;
        updateStatus(`Perchance: Mengisi prompt #${task.id.slice(0, 6)}...`, '#38bdf8');

        try {
            const { promptEl, negEl, genBtn } = findPerchanceInputs();
            if (!promptEl || !genBtn) {
                throw new Error('Input prompt atau tombol Generate Perchance tidak ditemukan.');
            }

            const beforeImgs = getPerchanceImages();
            const beforeSrcSet = new Set(beforeImgs.map((i) => i.currentSrc || i.src));

            setInputText(promptEl, task.prompt);
            if (negEl && task.negative_prompt) {
                setInputText(negEl, task.negative_prompt);
            }
            await sleep(400);
            genBtn.click();

            updateStatus('Perchance sedang merender gambar...', '#a855f7');

            let targetImg = null;
            let lastHb = Date.now();
            const startTime = Date.now();
            const maxWaitMs = 240000;

            while (Date.now() - startTime < maxWaitMs) {
                await sleep(1200);
                if (Date.now() - lastHb >= 6000) {
                    lastHb = Date.now();
                    bridgeRequest('POST', '/heartbeat_image', { id: task.id }).catch(() => {});
                }

                const currImgs = getPerchanceImages();
                const newImg = currImgs.find((img) => !beforeSrcSet.has(img.currentSrc || img.src));
                if (newImg && newImg.complete && newImg.naturalWidth >= 128) {
                    targetImg = newImg;
                    break;
                }
                if (forceSendRequested && currImgs.length > 0) {
                    targetImg = currImgs[currImgs.length - 1];
                    break;
                }
            }

            if (!targetImg) {
                throw new Error('Waktu tunggu render gambar Perchance habis (cek apakah ada verifikasi/CAPTCHA di layar).');
            }

            const b64 = await imageElementToBase64(targetImg);
            await postImageResultWithRetry(task.id, { image_b64: b64 });
            isBusy = false;
            forceSendRequested = false;
            updateStatus('Gambar terkirim! Siap tugas berikutnya', '#22c55e');
        } catch (err) {
            isBusy = false;
            forceSendRequested = false;
            updateStatus(`Kendala Perchance: ${err.message}`, '#ef4444');
            try {
                await postImageResultWithRetry(task.id, { error: err.message || String(err) });
            } catch (_) {}
        } finally {
            isBusy = false;
            forceSendRequested = false;
            currentTaskId = null;
        }
    }

    async function pollLoop() {
        const isTopWindow = (window.top === window.self);
        if (!isPerchancePage() || isTopWindow) {
            createStatusWidget();
        }
        try {
            const rawPending = sessionStorage.getItem('gw_pending_task');
            if (rawPending) {
                sessionStorage.removeItem('gw_pending_task');
                const pendingTask = JSON.parse(rawPending);
                if (pendingTask && pendingTask.id) {
                    await sleep(1000);
                    await executeTask(pendingTask, true);
                }
            }
        } catch (_) {}
        while (true) {
            if (!isPaused && !isBusy) {
                try {
                    if (isPerchancePage()) {
                        const { promptEl, genBtn } = findPerchanceInputs();
                        if (promptEl && genBtn) {
                            createStatusWidget();
                            const data = await bridgeRequest('GET', '/poll_image');
                            if (data && data.task && data.task.id) {
                                await executePerchanceImageTask(data.task);
                            } else {
                                updateStatus('Perchance Image Siap', '#22c55e');
                            }
                        } else if (isTopWindow) {
                            // Outer Perchance wrapper page: show active status while inner iframe handles generation
                            try {
                                await bridgeRequest('GET', '/status');
                                updateStatus('Perchance Aktif (Menunggu Generator)', '#22c55e');
                            } catch (_) {
                                updateStatus(`Menunggu GhostWriter (:${bridgePort})`, '#f59e0b');
                            }
                        }
                    } else {
                        const data = await bridgeRequest('GET', '/poll');
                        if (data && data.task && data.task.id) {
                            await executeTask(data.task);
                        } else {
                            updateStatus('Terhubung ke GhostWriter (Siap)', '#22c55e');
                        }
                    }
                } catch (_) {
                    if (!isPerchancePage() || isTopWindow) {
                        updateStatus(`Menunggu GhostWriter (:${bridgePort})`, '#f59e0b');
                    }
                }
            }
            await sleep(1500);
        }
    }

    setTimeout(pollLoop, 1500);
})();
