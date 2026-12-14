'use strict';

const $ = selector => document.querySelector(selector);
const statuses = {
  verified: { icon: 'check', label: 'Verified' },
  withheld: { icon: 'pause', label: 'Withheld' },
  rejected: { icon: 'cross', label: 'Rejected' },
};
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const integer = new Intl.NumberFormat('en-US');
const dayLabel = day => 'Jan ' + Number(day.slice(-2));
const format = (metric, value) => (metric === 'price' ? usd : integer).format(value);
const icon = name => '<svg class="icon" aria-hidden="true"><use href="#' + name + '"/></svg>';

function score(cases) {
  const passed = cases.filter(c => c.pass).length;
  $('#score').innerHTML = '<div class="row"><strong>' + passed + ' of ' + cases.length +
    ' checks passed</strong><a href="#brief">View brief ↓</a></div>' +
    '<div class="bar" aria-hidden="true"></div><div class="row legend"></div>';
  for (const [status, { label }] of Object.entries(statuses)) {
    const count = cases.filter(c => c.status === status).length;
    if (count) {
      const part = document.createElement('span');
      part.className = status;
      part.style.flexGrow = count;
      $('.bar').append(part);
    }
    const legend = document.createElement('span');
    legend.className = status;
    legend.textContent = count + ' ' + label.toLowerCase();
    $('.legend').append(legend);
    $('#filter option[value="' + status + '"]').disabled = !count;
  }
}

function start([tools, direct]) {
  const runs = { tools, direct };
  const { rows, source, model } = tools;
  let { cases, brief } = tools;
  let assisted = true;
  let filtered = cases;
  const params = new URLSearchParams(location.search);
  let current = cases.find(item => item.id === params.get('q')) || cases[2];
  let metric = 'price';
  let cursor = 0;
  const chart = $('#chart');
  const mobile = $('#mobile-question');
  const list = $('#questions');
  const last = rows.length - 1;

  $('#model').textContent = model;

  if (source.startsWith('https://')) $('#source').href = source;

  const tableRows = rows.map(row => {
    const tr = $('tbody').insertRow();
    for (const cell of [row.date, usd.format(row.price), integer.format(row.tx)]) {
      tr.insertCell().textContent = cell;
    }
    return tr;
  });

  function showQuestions() {
    list.replaceChildren();
    mobile.replaceChildren();
    filtered.forEach((item, index) => {
      const state = statuses[item.status];
      const button = document.createElement('button');
      button.innerHTML = icon(state.icon);
      button.append(item.question);
      button.setAttribute('aria-label', item.question + ' ' + state.label);
      button.onclick = () => choose(item);
      list.append(button);
      mobile.add(new Option((index + 1) + '. ' + item.question, item.id));
    });
  }

  function choose(item) {
    current = item;
    const url = new URL(location.href);
    url.searchParams.set('q', current.id);
    url.searchParams.set('run', assisted ? 'tools' : 'direct');
    history.replaceState(null, '', url);
    const index = filtered.indexOf(item);
    mobile.value = item.id;
    for (const button of list.children) button.removeAttribute('aria-current');
    const active = list.children[index];
    active.setAttribute('aria-current', 'true');
    const top = active.getBoundingClientRect().top - list.getBoundingClientRect().top;
    if (top < 0) list.scrollTop += top;
    else if (top + active.offsetHeight > list.clientHeight) {
      list.scrollTop += top + active.offsetHeight - list.clientHeight;
    }
    $('#step').textContent = item.id.toUpperCase() + ' · ' + (index + 1) + ' of ' + filtered.length;
    $('#back').disabled = index === 0;
    $('#next').disabled = index === filtered.length - 1;
    const status = statuses[item.status];
    $('#verdict').className = item.status;
    $('#verdict').innerHTML = icon(status.icon) + status.label;
    $('#prompt').textContent = item.question;
    $('#answer-label').textContent = assisted ? 'Tool result' : 'Model answer';
    if (assisted) {
      const fields = item.draft.split(' · ');
      const tool = document.createElement('code');
      tool.textContent = fields.pop();
      $('#draft').textContent = fields.join(' · ') + ' · ';
      $('#draft').append(tool);
    } else {
      $('#draft').textContent = item.draft;
    }
    $('#evidence').textContent = item.evidence;
    metric = item.metric === 'tx' ? 'tx' : 'price';
    const match = rows.findIndex(row => item.dates.includes(row.date));
    cursor = match < 0 ? last : match;
    tableRows.forEach((tr, i) => tr.classList.toggle('active', item.dates.includes(rows[i].date)));
    draw();
  }

  $('#back').onclick = () => choose(filtered[filtered.indexOf(current) - 1]);
  $('#next').onclick = () => choose(filtered[filtered.indexOf(current) + 1]);
  mobile.onchange = () => choose(filtered.find(c => c.id === mobile.value));
  $('#filter').onchange = event => {
    const value = event.target.value;
    filtered = cases.filter(item => value === 'all' || item.status === value);
    showQuestions();
    choose(filtered.includes(current) ? current : filtered[0]);
  };

  function layout() {
    const w = chart.clientWidth;
    const left = 58;
    return { w, left, step: (w - left - 20) / last, bottom: chart.clientHeight - 26 };
  }

  function draw() {
    const { w, left, step, bottom } = layout();
    if (!w) return;
    const row = rows[cursor];
    const value = format(metric, row[metric]);
    const label = metric === 'price' ? 'BTC price (USD)' : 'Daily transactions';
    $('#metric').textContent = label;
    $('#value').textContent = value;
    $('#day').textContent = dayLabel(row.date) + ', 2024 · UTC';
    chart.setAttribute('aria-valuenow', cursor + 1);
    chart.setAttribute('aria-valuemax', rows.length);
    chart.setAttribute('aria-valuetext', label + ' on ' + row.date + ', ' + value);
    document.querySelectorAll('[data-metric]').forEach(button => {
      button.setAttribute('aria-pressed', button.dataset.metric === metric);
    });
    const related = current.metric === metric || current.metric === 'both';
    const evidence = related ? current.dates : [];
    $('#key').classList.toggle('active', evidence.length > 0);
    $('#key').textContent = evidence.length ? 'Evidence for this question' :
      related ? 'No supporting data point' : 'Metric shown for context';

    const values = rows.map(r => r[metric]);
    const low = Math.min(...values);
    const high = Math.max(...values);
    const unit = 10 ** Math.floor(Math.log10((high - low || 1) / 3));
    const tick = [1, 2, 2.5, 5, 10].map(n => n * unit).find(v => v * 4 >= high - low);
    const min = Math.floor(low / tick) * tick;
    const max = Math.ceil(high / tick) * tick || tick;
    const x = i => left + step * i;
    const y = n => 12 + (bottom - 12) * (max - n) / (max - min || 1);
    const line = values.map((v, i) => x(i) + ',' + y(v)).join(' ');
    const svg = ['<svg aria-hidden="true"><defs><linearGradient id="wash" x2="0" y2="1">',
      '<stop stop-color="currentColor" stop-opacity=".14"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs>'];
    for (let n = min; n <= max; n += tick) {
      svg.push('<path d="M' + left + ' ' + y(n) + 'H' + x(last) + '" stroke="#dce5ef" stroke-dasharray="3 3"/>',
        '<text x="' + (left - 9) + '" y="' + (y(n) + 4) + '" text-anchor="end">' +
        (metric === 'price' ? '$' : '') + integer.format(n) + '</text>');
    }
    svg.push('<polygon fill="url(#wash)" points="' + left + ',' + bottom + ' ' + line + ' ' + x(last) + ',' + bottom + '"/>',
      '<polyline points="' + line + '" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/>',
      '<path d="M' + x(cursor) + ' 7V' + bottom + '" stroke="currentColor" stroke-dasharray="3 3" opacity=".48"/>');
    rows.forEach((r, i) => {
      const anchor = ' cx="' + x(i) + '" cy="' + y(values[i]) + '"';
      const relevant = evidence.includes(r.date);
      if (cursor === i) svg.push('<circle' + anchor + ' r="9" fill="currentColor" opacity=".16"/>');
      svg.push('<circle' + anchor + ' r="' + (relevant ? 5 : 3.6) +
        '" fill="' + (relevant ? 'currentColor' : 'white') + '" stroke="currentColor" stroke-width="2"/>',
        '<text class="' + (cursor === i ? 'selected' : '') + '" x="' + x(i) + '" y="' + (bottom + 20) +
        '" text-anchor="middle">' + (step < 48 ? r.date.slice(-2) : dayLabel(r.date)) + '</text>');
    });
    chart.innerHTML = svg.join('') + '</svg>';
  }

  function inspect(index) {
    cursor = Math.min(last, Math.max(0, index));
    draw();
  }
  chart.onkeydown = event => {
    const move = { ArrowLeft: cursor - 1, ArrowRight: cursor + 1, ArrowDown: cursor - 1,
      ArrowUp: cursor + 1, Home: 0, End: last };
    if (Object.hasOwn(move, event.key)) {
      event.preventDefault();
      inspect(move[event.key]);
    }
  };
  chart.onpointerdown = chart.onpointermove = event => {
    const { left, step } = layout();
    const point = Math.round((event.clientX - chart.getBoundingClientRect().left - left) / step);
    if (point !== cursor) inspect(point);
  };
  document.querySelectorAll('[data-metric]').forEach(button => {
    button.onclick = () => {
      metric = button.dataset.metric;
      draw();
    };
  });
  $('#table-toggle').onclick = event => {
    const table = $('#data-table');
    table.hidden = !table.hidden;
    event.target.setAttribute('aria-expanded', !table.hidden);
    event.target.textContent = table.hidden ? 'Show data table' : 'Hide data table';
  };
  $('#copy-brief').onclick = async () => {
    const message = $('#copy-state');
    try {
      await navigator.clipboard.writeText(brief + '\n\nCC BY-NC 4.0 · https://creativecommons.org/licenses/by-nc/4.0/\n' + source);
      message.textContent = 'Copied with source link.';
    } catch {
      const range = document.createRange();
      range.selectNodeContents($('#brief'));
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      message.textContent = 'Brief selected. Use your device’s Copy command.';
    }
  };

  function selectRun(name) {
    const selected = current.id;
    assisted = name === 'tools';
    ({ cases, brief } = runs[name]);
    $('#copy-state').textContent = '';
    $('#method').textContent = assisted
      ? 'The model chose a tool. Python computed the result or returned no answer.'
      : 'The model read the table and supplied both the answer and the source date itself.';
    $('#run-link').href = assisted ? './data.json' : './baseline.json';
    document.querySelectorAll('[data-run]').forEach(button => {
      button.setAttribute('aria-pressed', button.dataset.run === name);
    });
    score(cases);
    $('#brief').replaceChildren();
    for (const text of brief.split(/(\[Q\d+\])/g)) {
      const target = cases.find(item => '[' + item.id.toUpperCase() + ']' === text);
      if (!target) {
        $('#brief').append(text);
        continue;
      }
      const link = document.createElement('button');
      link.textContent = text;
      link.setAttribute('aria-label', 'Review ' + target.question);
      link.onclick = () => {
        $('#filter').value = 'all';
        filtered = cases;
        showQuestions();
        choose(target);
        $('#prompt').tabIndex = -1;
        $('#prompt').focus();
        $('.review').scrollIntoView({ block: 'start' });
      };
      $('#brief').append(link);
    }
    const target = cases.find(item => item.id === selected) || cases[0];
    const filter = $('#filter');
    if (filter.value !== target.status) filter.value = 'all';
    filtered = cases.filter(item => filter.value === 'all' || item.status === filter.value);
    showQuestions();
    choose(target);
  }

  $('#desk').hidden = false;
  document.querySelectorAll('[data-run]').forEach(button => {
    const name = button.dataset.run;
    const items = runs[name].cases;
    button.querySelector('span').textContent = items.filter(c => c.pass).length + '/' + items.length;
    button.onclick = () => selectRun(name);
  });
  selectRun(params.get('run') === 'direct' ? 'direct' : 'tools');
  new ResizeObserver(draw).observe(chart);
  $('#loading').hidden = true;
}

async function loadRun(file) {
  const response = await fetch(file);
  if (!response.ok) throw new Error('Run unavailable');
  return response.json();
}

Promise.all([loadRun('./data.json'), loadRun('./baseline.json')])
  .then(start)
  .catch(error => {
    $('#desk').hidden = true;
    $('#loading').textContent = 'Could not load the saved run. Check the data file and reload the page.';
    console.error(error);
  });
