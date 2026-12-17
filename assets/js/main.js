/*
 * Interactions for the "Silicon to Settlement" workbench.
 *
 * Each feature is an independent init function, so one failing never blocks
 * the others. Motion is transform / opacity only. Under reduced motion the
 * page keeps its final states and the 3D preview is never loaded. The page
 * is laid out as an app: sidebar of files, editor tabs, status bar.
 */
(() => {
  'use strict';

  const reduceQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  const previewQuery = window.matchMedia('(min-width: 1180px) and (hover: hover) and (pointer: fine)');
  const motionOK = () => !reduceQuery.matches;
  const hasIO = 'IntersectionObserver' in window;
  const $ = (sel, scope = document) => scope.querySelector(sel);
  const $$ = (sel, scope = document) => [...scope.querySelectorAll(sel)];
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

  /** Run one feature and report a failure without stopping the rest of the page. */
  function feature(name, init) {
    try {
      init();
    } catch (err) {
      console.warn(`[portfolio] "${name}" skipped: ${err instanceof Error ? err.message : err}`);
    }
  }

  /* ---- one shared, rAF-throttled scroll loop ---- */
  const scrollJobs = [];
  let scrollQueued = false;
  function queueScroll() {
    if (scrollQueued) return;
    scrollQueued = true;
    requestAnimationFrame(() => {
      scrollQueued = false;
      const vh = window.innerHeight;
      for (const job of scrollJobs) job(vh);
    });
  }

  /* ---- status bar, toast, clipboard ---- */
  function setStatus(text) {
    const el = $('[data-status-text]');
    if (el) el.textContent = text;
  }

  let toastTimer = 0;
  function showToast(message) {
    const toast = $('#toast');
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add('is-on');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.remove('is-on'), 2600);
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch {
      // Clipboard API refused (permissions or insecure context): use the fallback.
    }
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.append(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand('copy');
    } catch {
      ok = false;
    }
    area.remove();
    return ok;
  }

  async function copyAndTell(text, message) {
    const ok = await copyText(text);
    showToast(ok ? message : 'Could not copy. Please select it by hand.');
  }

  function initCopy() {
    $$('[data-copy]').forEach((btn) => {
      btn.addEventListener('click', () => copyAndTell(btn.dataset.copy, btn.dataset.copied ?? 'Copied'));
    });
  }

  /* ---- scroll reveal ---- */
  function initReveal() {
    const items = $$('[data-reveal]');
    if (!motionOK() || !hasIO) {
      items.forEach((el) => el.classList.add('in'));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add('in');
        io.unobserve(entry.target);
      }
    }, { threshold: 0.1, rootMargin: '0px 0px -6% 0px' });
    items.forEach((el) => io.observe(el));
  }

  /* ---- hero phrase: the copper trace and the double rule draw themselves ---- */
  function initPhrase() {
    const phrase = $('[data-phrase]');
    if (phrase) requestAnimationFrame(() => requestAnimationFrame(() => phrase.classList.add('in')));
  }

  /* ---- ledger: entries post one by one; the preview follows the entry being read ---- */
  function canUseGL() {
    if (!motionOK() || navigator.connection?.saveData) return false;
    if (typeof navigator.deviceMemory === 'number' && navigator.deviceMemory < 4) return false;
    try {
      return Boolean(document.createElement('canvas').getContext('webgl2'));
    } catch {
      return false;
    }
  }

  function initLedger() {
    const section = $('#ledger');
    const grid = $('.ledger-grid', section ?? document);
    if (!section || !grid) return;
    const entries = $$('.entry', grid);
    const scaleValue = $('[data-scale-value]', grid);
    const scaleBar = $('[data-scale-bar]', grid);
    const POST_STEP_MS = 380;
    // One colour per entry, bright enough for the dark panel: silkscreen, copper, signal blue, mint.
    const COLORS = ['#EAF0E8', '#E59C63', '#8FBDE6', '#62D9A9'];
    const outline = $$('.outline a');
    let gl = null;
    let inView = false;
    let current = -1;
    let timers = [];

    /** The run: every entry is posted to the ledger in order. */
    const post = () => {
      timers.forEach(window.clearTimeout);
      timers = [];
      if (!motionOK()) {
        setStatus(`${entries.length} entries posted`);
        return;
      }
      grid.classList.add('ledger-live');
      entries.forEach((e) => e.classList.remove('is-posted'));
      setStatus('Posting entries');
      entries.forEach((entry, i) => {
        timers.push(window.setTimeout(() => entry.classList.add('is-posted'), 250 + i * POST_STEP_MS));
      });
      timers.push(window.setTimeout(() => setStatus(`${entries.length} entries posted`), 250 + entries.length * POST_STEP_MS));
    };

    $$('[data-run]').forEach((btn) => btn.addEventListener('click', () => {
      section.scrollIntoView({ behavior: motionOK() ? 'smooth' : 'auto', block: 'start' });
      window.setTimeout(post, motionOK() ? 450 : 0);
    }));

    const select = (index) => {
      if (index === current) return;
      current = index;
      const entry = entries[index];
      if (scaleValue) scaleValue.textContent = entry.dataset.scale ?? '';
      scaleBar?.style.setProperty('--n', entry.dataset.scaleN ?? '0');
      // The sidebar timeline fills in up to the entry being read.
      outline.forEach((link, i) => link.classList.toggle('is-done', i <= index));
    };
    select(0);

    scrollJobs.push((vh) => {
      if (!inView) return;
      const line = vh * 0.5;
      let index = 0;
      let local = 0;
      entries.forEach((entry, i) => {
        const r = entry.getBoundingClientRect();
        if (r.top <= line) {
          index = i;
          local = clamp((line - r.top) / r.height, 0, 1);
        }
      });
      select(index);
      // Hold each shape while its entry is read, then blend into the next.
      const blend = index < entries.length - 1 ? clamp((local - 0.6) / 0.4, 0, 1) : 0;
      gl?.setProgress(index + blend);
    });

    if (!hasIO) return;
    const syncRunning = () => gl?.setRunning(inView && previewQuery.matches);
    let posted = false;
    new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      syncRunning();
      if (inView) queueScroll();
      if (inView && !posted) {
        posted = true;
        post();
      }
    }, { rootMargin: '-10% 0px' }).observe(grid);
    previewQuery.addEventListener('change', syncRunning);

    // The 3D bundle is fetched only on wide, mouse-driven screens, after the first scroll.
    const host = $('#sculpture');
    if (!host || !previewQuery.matches || !canUseGL()) return;
    const near = new IntersectionObserver(async ([entry]) => {
      if (!entry.isIntersecting) return;
      near.disconnect();
      try {
        const { createJourneyScene } = await import('./scene.js');
        grid.classList.add('has-gl');
        gl = createJourneyScene({ host, colors: COLORS });
        syncRunning();
        queueScroll();
      } catch (err) {
        grid.classList.remove('has-gl');
        console.warn(`[portfolio] 3D preview unavailable, keeping the drawings: ${err instanceof Error ? err.message : err}`);
      }
    }, { rootMargin: '500px 0px' });
    const arm = () => near.observe(section);
    if (window.scrollY > 0) arm();
    else window.addEventListener('scroll', arm, { once: true, passive: true });
  }

  /* ---- match demo: watch it run, or match the entries yourself ---- */
  function initRecon() {
    const el = $('#recon');
    if (!el) return;
    const pairs = $$('.pair', el);
    const needs = pairs.map((p) => $('.need', p));
    const sols = pairs.map((p) => $('.sol', p));
    const statusEl = $('[data-status]', el);
    const meterEl = $('[data-meter]', el);
    const hintEl = $('[data-hint]', el);
    const DONE_LABEL = statusEl.textContent;
    const STEP_MS = 420;
    const START_MS = 350;
    let timers = [];
    let picked = -1;

    const handled = () => pairs.filter((p) => p.classList.contains('is-matched') || p.classList.contains('is-exc')).length;
    const setState = (state, label) => {
      el.dataset.state = state;
      statusEl.textContent = label;
    };
    const settle = (pair) => {
      pair.classList.add(pair.classList.contains('pair-x') ? 'is-exc' : 'is-matched');
      meterEl.style.transform = `scaleX(${handled() / pairs.length})`;
    };
    const leaveManual = () => {
      el.classList.remove('is-manual');
      hintEl.hidden = true;
      picked = -1;
      for (const node of [...needs, ...sols]) {
        node.removeAttribute('role');
        node.removeAttribute('tabindex');
        node.removeAttribute('aria-pressed');
        node.classList.remove('is-picked');
      }
    };
    const reset = () => {
      timers.forEach(window.clearTimeout);
      timers = [];
      leaveManual();
      pairs.forEach((p) => p.classList.remove('is-matched', 'is-exc', 'is-wrong'));
      meterEl.style.transform = 'scaleX(0)';
      el.classList.add('is-live');
    };
    const play = () => {
      reset();
      setState('running', 'Matching');
      pairs.forEach((pair, i) => timers.push(window.setTimeout(() => settle(pair), START_MS + i * STEP_MS)));
      timers.push(window.setTimeout(() => setState('done', DONE_LABEL), START_MS + pairs.length * STEP_MS));
    };

    /** Shuffle so that no bank entry starts on its own row. */
    const scrambleRows = () => {
      const n = pairs.length;
      let order;
      do {
        order = [...Array(n).keys()];
        for (let i = n - 1; i > 0; i -= 1) {
          const j = Math.floor(Math.random() * (i + 1));
          [order[i], order[j]] = [order[j], order[i]];
        }
      } while (order.some((row, i) => row === i));
      pairs.forEach((p, i) => p.style.setProperty('--shift', String(order[i] - i)));
    };
    const startManual = () => {
      reset();
      scrambleRows();
      el.classList.add('is-manual');
      hintEl.hidden = false;
      setState('manual', 'Your turn');
      for (const node of [...needs, ...sols]) {
        node.setAttribute('role', 'button');
        node.setAttribute('tabindex', '0');
      }
      needs.forEach((n) => n.setAttribute('aria-pressed', 'false'));
    };
    const pickNeed = (i) => {
      if (!el.classList.contains('is-manual')) return;
      picked = i;
      needs.forEach((n, k) => {
        n.classList.toggle('is-picked', k === i);
        n.setAttribute('aria-pressed', String(k === i));
      });
    };
    const pickSol = (j) => {
      if (!el.classList.contains('is-manual') || picked < 0) return;
      const pair = pairs[j];
      if (picked !== j) {
        pair.classList.remove('is-wrong');
        void pair.offsetWidth; // restart the shake
        pair.classList.add('is-wrong');
        setState('mismatch', 'Not a match');
        timers.push(window.setTimeout(() => {
          pair.classList.remove('is-wrong');
          if (el.classList.contains('is-manual')) setState('manual', 'Your turn');
        }, 650));
        return;
      }
      needs[j].classList.remove('is-picked');
      picked = -1;
      settle(pair);
      if (pair.classList.contains('pair-x')) showToast('Amounts differ, so it is flagged for review.');
      if (handled() === pairs.length) {
        leaveManual();
        setState('done', DONE_LABEL);
      }
    };
    const onKey = (fn) => (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault();
      fn();
    };
    needs.forEach((n, i) => {
      n.addEventListener('click', () => pickNeed(i));
      n.addEventListener('keydown', onKey(() => pickNeed(i)));
    });
    sols.forEach((s, j) => {
      s.addEventListener('click', () => pickSol(j));
      s.addEventListener('keydown', onKey(() => pickSol(j)));
    });
    $('[data-try]', el)?.addEventListener('click', startManual);
    $('[data-replay]', el)?.addEventListener('click', play);

    // Run once on arrival. Without motion the markup already shows the result.
    if (!motionOK() || !hasIO) return;
    reset();
    setState('running', 'Queued');
    const io = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      io.disconnect();
      play();
    }, { threshold: 0.4 });
    io.observe(el);
  }

  /* ---- layers: one open at a time ---- */
  function initStrata() {
    const buttons = $$('#strata .stratum');
    buttons.forEach((target) => target.addEventListener('click', () => {
      buttons.forEach((btn) => {
        const body = document.getElementById(btn.getAttribute('aria-controls'));
        const on = btn === target && btn.getAttribute('aria-expanded') !== 'true';
        btn.setAttribute('aria-expanded', String(on));
        body.hidden = !on;
        if (on && motionOK() && body.animate) {
          body.animate([{ opacity: 0, transform: 'translateY(-6px)' }, { opacity: 1, transform: 'none' }], { duration: 300, easing: 'cubic-bezier(.2,.7,.2,1)' });
        }
      });
    }));
  }

  /* ---- command palette: Ctrl/Cmd+K, "/" or the toolbar button ---- */
  function initPalette() {
    const dialog = $('#palette');
    const input = $('#palette-input');
    if (!dialog || !input || typeof dialog.showModal !== 'function') return;
    const items = $$('.palette-item', dialog);
    let active = 0;

    const shown = () => items.filter((item) => !item.parentElement.hidden);
    const mark = () => {
      const list = shown();
      active = clamp(active, 0, Math.max(0, list.length - 1));
      items.forEach((item) => item.classList.remove('is-active'));
      list[active]?.classList.add('is-active');
    };
    const filter = () => {
      const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
      items.forEach((item) => {
        const hay = `${item.textContent} ${item.dataset.keys ?? ''}`.toLowerCase();
        item.parentElement.hidden = !words.every((w) => hay.includes(w));
      });
      active = 0;
      mark();
    };
    const open = () => {
      if (dialog.open) return;
      input.value = '';
      filter();
      dialog.showModal();
      input.focus();
    };
    const run = (item) => {
      dialog.close();
      if (item.dataset.go) {
        document.querySelector(item.dataset.go)?.scrollIntoView({ behavior: motionOK() ? 'smooth' : 'auto', block: 'start' });
      } else if (item.dataset.do === 'copy') {
        copyAndTell('charushukla4u@gmail.com', 'Email address copied');
      } else if (item.dataset.do === 'print') {
        window.print();
      }
    };

    $$('[data-palette]').forEach((btn) => btn.addEventListener('click', open));
    items.forEach((item) => item.addEventListener('click', () => run(item)));
    input.addEventListener('input', filter);
    input.addEventListener('keydown', (e) => {
      const list = shown();
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        active = (active + (e.key === 'ArrowDown' ? 1 : list.length - 1)) % Math.max(1, list.length);
        mark();
      } else if (e.key === 'Enter' && list[active]) {
        e.preventDefault();
        run(list[active]);
      }
    });
    dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
    document.addEventListener('keydown', (e) => {
      const typing = /^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName ?? '');
      if ((e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) {
        e.preventDefault();
        open();
      }
    });
  }

  /* ---- small touches ---- */
  function initMedal() {
    const medal = $('[data-medal]');
    if (!medal) return;
    let turns = 0;
    medal.addEventListener('click', () => {
      turns += 1;
      medal.style.setProperty('--turn', String(turns));
    });
  }

  function initPrint() {
    $$('[data-print]').forEach((btn) => btn.addEventListener('click', () => window.print()));
  }

  /* ---- local time in Ujjain: digits that roll, in the hero and the status bar ---- */
  function initClocks() {
    const clocks = $$('[data-clock]');
    if (!clocks.length) return;
    // Throws on a browser without time-zone data; feature() then leaves the clocks hidden.
    const format = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    const faces = clocks.map((clock) => {
      const text = $('[data-clock-text]', clock);
      const face = document.createElement('span');
      face.className = 'clock-face';
      face.setAttribute('aria-hidden', 'true');
      const rolls = [];
      for (const slot of 'dd:dd') {
        if (slot === ':') {
          face.append(':');
          continue;
        }
        const digit = document.createElement('span');
        digit.className = 'digit';
        const roll = document.createElement('span');
        roll.className = 'digit-roll';
        for (let n = 0; n < 10; n += 1) {
          const cell = document.createElement('span');
          cell.textContent = String(n);
          roll.append(cell);
        }
        digit.append(roll);
        face.append(digit);
        rolls.push(roll);
      }
      text.classList.add('vh');
      clock.append(face);
      return { text, rolls };
    });

    let shown = '';
    const tick = () => {
      const now = format.format(new Date()); // "21:46"
      if (now === shown) return;
      shown = now;
      const digits = now.replace(/\D/g, '');
      for (const { text, rolls } of faces) {
        text.textContent = now;
        rolls.forEach((roll, i) => roll.style.setProperty('--d', digits[i] ?? '0'));
      }
    };
    $$('[data-clock-wrap]').forEach((el) => { el.hidden = false; });
    // Start at 00:00 for one frame so the digits roll up to the real time.
    faces.forEach(({ text }) => { text.textContent = format.format(new Date()); });
    requestAnimationFrame(() => requestAnimationFrame(tick));
    window.setInterval(tick, 1000);
  }

  /* ---- explorer and tabs: mark the section being read, mirror it in the status bar ---- */
  function initExplorer() {
    const nav = $('.explorer');
    if (!nav || !hasIO) return;
    const sectionLabel = $('[data-status-section]');
    const tabs = $$('.tabs a');
    const links = new Map();
    $$('a[href^="#"]', nav).forEach((a) => links.set(a.getAttribute('href').slice(1), a));
    const io = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const link = links.get(entry.target.id);
        if (!link) continue;
        links.forEach((a) => a.removeAttribute('aria-current'));
        link.setAttribute('aria-current', 'true');
        tabs.forEach((tab) => tab.classList.toggle('is-active', tab.getAttribute('href') === `#${entry.target.id}`));
        if (sectionLabel) sectionLabel.textContent = $('.nav-app', link)?.textContent ?? '';
        // Keep the active name in view in the phone strip without moving the page.
        if (nav.scrollWidth > nav.clientWidth) nav.scrollTo({ left: link.offsetLeft - 16, behavior: motionOK() ? 'smooth' : 'auto' });
      }
    }, { rootMargin: '-45% 0px -50% 0px' });
    links.forEach((_, id) => {
      const section = document.getElementById(id);
      if (section) io.observe(section);
    });
  }

  function boot() {
    feature('copy buttons', initCopy);
    feature('scroll reveal', initReveal);
    feature('hero phrase', initPhrase);
    feature('ledger', initLedger);
    feature('match demo', initRecon);
    feature('layers', initStrata);
    feature('command palette', initPalette);
    feature('medal', initMedal);
    feature('print brief', initPrint);
    feature('local time', initClocks);
    feature('explorer', initExplorer);

    window.addEventListener('scroll', queueScroll, { passive: true });
    window.addEventListener('resize', queueScroll, { passive: true });
    queueScroll();
    window.__portfolioReady = true;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot, { once: true });
  } else {
    boot();
  }
})();
