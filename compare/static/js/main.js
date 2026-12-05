document.addEventListener('DOMContentLoaded', function () {
  initReveal();
  initSourceCards();
  initDropzones();
  initCounters();
  initSwap();
  initSubmit();
  initTabs();
  initMarks();
  initCopy();
  initHistory();
  initDeletes();
  initStats();
});

function formatSize(bytes) {
  if (!bytes) return '0 KB';
  const units = ['B', 'KB', 'MB', 'GB'];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return (bytes / Math.pow(1024, index)).toFixed(index ? 1 : 0) + ' ' + units[index];
}

function initReveal() {
  const items = document.querySelectorAll('.reveal');
  if (!('IntersectionObserver' in window)) {
    items.forEach(function (item) { item.classList.add('visible'); });
    return;
  }
  const observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add('visible');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.08 });
  items.forEach(function (item) { observer.observe(item); });
}

function initSourceCards() {
  document.querySelectorAll('.source-card').forEach(function (card) {
    const radios = card.querySelectorAll('input[type="radio"][name^="kind"]');
    if (!radios.length) return;
    const side = radios[0].name.replace('kind', '');
    const update = function () {
      const selected = card.querySelector('input[type="radio"]:checked');
      if (!selected) return;
      card.querySelectorAll('.pane').forEach(function (pane) {
        pane.classList.toggle('active', pane.dataset.pane === selected.value + side);
      });
    };
    radios.forEach(function (radio) { radio.addEventListener('change', update); });
    update();
  });
}

function initDropzones() {
  document.querySelectorAll('[data-dropzone]').forEach(function (zone) {
    const input = zone.querySelector('input[type="file"]');
    const meta = document.querySelector('[data-filemeta="' + input.name + '"]');
    const show = function (file) {
      if (meta) meta.textContent = file ? file.name + ' · ' + formatSize(file.size) : '';
    };
    zone.addEventListener('click', function (event) {
      if (event.target !== input) input.click();
    });
    zone.addEventListener('keydown', function (event) {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        input.click();
      }
    });
    ['dragenter', 'dragover'].forEach(function (type) {
      zone.addEventListener(type, function (event) {
        event.preventDefault();
        zone.classList.add('dragover');
      });
    });
    ['dragleave', 'drop'].forEach(function (type) {
      zone.addEventListener(type, function (event) {
        event.preventDefault();
        zone.classList.remove('dragover');
      });
    });
    zone.addEventListener('drop', function (event) {
      const files = event.dataTransfer.files;
      if (files && files.length) {
        input.files = files;
        show(files[0]);
      }
    });
    input.addEventListener('change', function () { show(input.files[0]); });
  });
}

function initCounters() {
  document.querySelectorAll('textarea[id^="text"]').forEach(function (area) {
    const counter = document.querySelector('[data-counter="' + area.id + '"]');
    const update = function () {
      if (counter) counter.textContent = area.value.length + ' 字';
      area.style.height = 'auto';
      area.style.height = Math.max(area.scrollHeight, 212) + 'px';
    };
    area.addEventListener('input', update);
    update();
  });
}

function initSwap() {
  const button = document.getElementById('swapBtn');
  if (!button) return;
  button.addEventListener('click', function () {
    ['text', 'url'].forEach(function (prefix) {
      const first = document.getElementById(prefix + '1');
      const second = document.getElementById(prefix + '2');
      if (!first || !second) return;
      const value = first.value;
      first.value = second.value;
      second.value = value;
      first.dispatchEvent(new Event('input'));
      second.dispatchEvent(new Event('input'));
    });
    const first = document.querySelector('input[name="kind1"]:checked');
    const second = document.querySelector('input[name="kind2"]:checked');
    if (first && second) {
      const value = first.value;
      document.querySelector('input[name="kind1"][value="' + second.value + '"]').checked = true;
      document.querySelector('input[name="kind2"][value="' + value + '"]').checked = true;
      document.querySelectorAll('input[name^="kind"]').forEach(function (radio) {
        radio.dispatchEvent(new Event('change'));
      });
    }
  });
}

function initSubmit() {
  const form = document.getElementById('compareForm');
  if (!form) return;
  form.addEventListener('submit', function (event) {
    const action = event.submitter ? event.submitter.value : 'compare';
    if (action !== 'compare') return;
    const overlay = document.getElementById('scanOverlay');
    if (overlay) overlay.classList.add('show');
    setTimeout(function () {
      const current = document.getElementById('scanOverlay');
      if (current) current.classList.remove('show');
    }, 10000);
  });
  document.addEventListener('keydown', function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
      event.preventDefault();
      const button = form.querySelector('button[value="compare"]');
      if (button) form.requestSubmit(button);
    }
  });
}

function initTabs() {
  document.querySelectorAll('.mini-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      document.querySelectorAll('.mini-tab').forEach(function (item) {
        item.classList.toggle('active', item === tab);
      });
      document.querySelectorAll('.tab-panel').forEach(function (panel) {
        const active = panel.dataset.panel === tab.dataset.target;
        panel.classList.toggle('active', active);
        panel.hidden = !active;
      });
    });
  });
}

function initMarks() {
  const marks = Array.from(document.querySelectorAll('[data-diff-body] .mark'));
  const counter = document.getElementById('markCounter');
  const previous = document.getElementById('prevMark');
  const next = document.getElementById('nextMark');
  if (!marks.length) return;
  let current = -1;
  if (counter) counter.textContent = '0 / ' + marks.length;
  const move = function (step) {
    if (current >= 0) marks[current].classList.remove('mark-active');
    current = (current + step + marks.length) % marks.length;
    marks[current].classList.add('mark-active');
    marks[current].scrollIntoView({ behavior: 'smooth', block: 'center' });
    if (counter) counter.textContent = (current + 1) + ' / ' + marks.length;
  };
  if (previous) previous.addEventListener('click', function () { move(-1); });
  if (next) next.addEventListener('click', function () { move(1); });
}

function initCopy() {
  document.querySelectorAll('[data-copy]').forEach(function (button) {
    button.addEventListener('click', function () {
      const target = document.getElementById(button.dataset.copy);
      if (!target) return;
      navigator.clipboard.writeText(target.textContent).then(function () {
        const original = button.textContent;
        button.textContent = '已复制';
        setTimeout(function () { button.textContent = original; }, 1800);
      }).catch(function () {
        const range = document.createRange();
        range.selectNodeContents(target);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
      });
    });
  });
}

function initHistory() {
  const filter = document.getElementById('historyFilter');
  if (!filter) return;
  filter.addEventListener('input', function () {
    const query = filter.value.trim().toLowerCase();
    document.querySelectorAll('.history-table tbody tr').forEach(function (row) {
      row.style.display = row.dataset.search.toLowerCase().includes(query) ? '' : 'none';
    });
  });
}

function initDeletes() {
  document.querySelectorAll('[data-confirm]').forEach(function (button) {
    button.addEventListener('click', function (event) {
      if (!window.confirm(button.dataset.confirm)) event.preventDefault();
    });
  });
}

function initStats() {
  document.querySelectorAll('.stat-value').forEach(function (element) {
    const target = parseFloat(element.dataset.target || '0') * parseFloat(element.dataset.scale || '1');
    const suffix = element.dataset.suffix || '';
    const decimals = target < 10 && !Number.isInteger(target) ? 1 : 0;
    const start = performance.now();
    const duration = 1400;
    const step = function (now) {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      element.textContent = (target * eased).toFixed(decimals) + suffix;
      if (progress < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
  document.querySelectorAll('.gauge').forEach(function (gauge) {
    const value = Math.max(0, Math.min(1, parseFloat(gauge.dataset.value || '0')));
    const number = gauge.querySelector('.gauge-number');
    const start = performance.now();
    const duration = 1400;
    const step = function (now) {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const percent = value * 100 * eased;
      gauge.style.setProperty('--pct', percent.toFixed(1));
      if (number) number.textContent = percent.toFixed(1) + '%';
      if (progress < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}
