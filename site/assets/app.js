/* 黄金周报 · 前端渲染(原生 JS + ECharts) */
(function () {
  'use strict';

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const num = (v, d = 0) => (v === null || v === undefined || isNaN(v) ? '—'
    : Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }));
  const sign = (v, d = 2, u = '') => (v === null || v === undefined || isNaN(v) ? '—'
    : (v > 0 ? '+' : '') + Number(v).toFixed(d) + u);
  const cls = (v) => (v > 0 ? 'up' : v < 0 ? 'down' : '');
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  const C = {
    gold: '#e2b45c', gold2: '#f0cf8c', blue: '#7aa2f7', purple: '#b57edc',
    dull: '#55637a', up: '#f6465d', down: '#0ecb81', txt: '#e9edf4', muted: '#8b96a8'
  };

  const MA_KEYS = { weekly: ['4', '13', '26', '52'], monthly: ['3', '6', '12'], daily: ['20', '60', '120', '250'] };
  const MA_COLORS = ['#e2b45c', '#7aa2f7', '#b57edc', '#5fbf9f'];
  const PER_MONTH = { weekly: 4.33, monthly: 1, daily: 21 };

  let DATA = null, chart = null, radarChart = null, foldsWired = false;
  let tf = 'weekly', zoomMonths = 36, scTab = 'weekly', rvTab = 'weekly', olTab = 'calendar', moIdx = 0;

  /* ---------------------------------------------------- 加载 */
  async function boot() {
    const qs = new URLSearchParams(location.search);
    const date = qs.get('date');
    const target = date ? `data/daily/${date}.json` : 'data/latest.json';
    try {
      const res = await fetch(target, { cache: 'no-cache' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      DATA = await res.json();
    } catch (err) {
      $('#warn').hidden = false;
      $('#warn').textContent = '数据加载失败:' + err.message + ',正在尝试最近一期…';
      try {
        DATA = await (await fetch('data/latest.json', { cache: 'no-cache' })).json();
      } catch (e) { $('#warn').textContent = '数据加载失败,请稍后刷新。'; return; }
    }
    if (DATA.warn) { $('#warn').hidden = false; $('#warn').textContent = DATA.warn; }
    if (date) {
      $('#warn').hidden = false;
      $('#warn').textContent = '正在查看历史归档:' + DATA.asof.week_end + '(周判断)。最新一期请点右上角「归档」→「返回最新」。';
    }
    render();
  }

  function render() {
    const d = DATA;
    document.title = `黄金周报 ${d.asof.week_end} · 4周${d.verdict.w4.direction} · 3月${d.verdict.m3.direction}`;
    renderHeader(d);
    renderHero(d);
    renderRead(d);
    renderVerdict(d);
    renderBrief(d);
    renderChanges(d);
    renderYear(d);
    renderChart(d);
    renderLevels(d);
    renderScores();
    renderMacro(d);
    renderParticipants(d);
    renderMonthly();
    renderChecks();
    renderOutlook(d);
    renderReview();
    $('#disclaimer').textContent = d.disclaimer || '';
    $('#foot-meta').textContent =
      `生成于 ${d.generated_at} · 行情源:新浪财经 / FRED · 周线判断基准日 ${d.asof.week_end}`;
    if (!foldsWired) { wireFolds(); foldsWired = true; }
  }

  /* ---------------------------------------------------- 折叠低频模块 */
  function wireFolds() {
    $$('.foldable .fold-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const sec = btn.closest('.foldable');
        const collapsed = sec.classList.toggle('collapsed');
        btn.textContent = collapsed ? '展开' : '收起';
        btn.setAttribute('aria-expanded', String(!collapsed));
        if (!collapsed && chart) chart.resize();
      });
    });
  }

  /* ---------------------------------------------------- 昨日变动解读 */
  function renderRead(d) {
    const r = d.daily_read;
    const sec = $('#sec-read');
    if (!sec) return;
    const techRows = (r && (r.rows || r.tech)) || [];
    if (!r || !techRows.length) { sec.hidden = true; return; }
    sec.hidden = false;
    $('#read-asof').textContent =
      `${r.label} ${r.date.slice(5)} 日线 · 周线基准 ${d.asof.week_end.slice(5)}(判断不随日内变动)`;

    const cell = (x, extra) => `
      <div class="rr${extra || ''}">
        <span class="rr-k">${esc(x.k)}</span>
        <span class="rr-v ${x.dir > 0 ? 'up' : x.dir < 0 ? 'down' : ''}">${esc(x.v)}</span>
        <span class="rr-n">${esc(x.note || '')}</span>
      </div>`;
    $('#read-tech').innerHTML = techRows.map((x) => cell(x, '')).join('');

    const im = r.impact || {};
    const lead = $('#read-impact-lead');
    lead.textContent = im.headline || '—';
    lead.className = im.changed ? 'ri-changed' : '';
    $('#read-impact').innerHTML = (im.rows || [])
      .map((x) => cell(x, x.changed ? ' rr-chg' : '')).join('');

    const ext = r.external || {};
    const extRows = ext.rows || [];
    const sub = $('#read-ext-sub');
    if (sub) sub.hidden = !extRows.length;
    const extLead = $('#read-ext-lead');
    if (extLead) extLead.textContent = ext.headline || '';
    $('#read-ext').innerHTML = extRows.map((x) => cell(x, '')).join('');

    renderNews(r);
    const note = r.note;
    const nb = $('#read-note');
    if (nb) {
      const secs = (((note && note.sections) || [])).filter((s) => s && s.text);
      nb.hidden = !secs.length;
      if (secs.length) {
        const total = secs.reduce((a, x) => a + (x.text || '').length, 0);
        nb.innerHTML =
          `<div class="note-head">${esc(note.title || '当日叙事')}`
          + `<span>${esc(note.author || '')} ${esc(note.updated || '')} · ${total} 字</span></div>`
          + (note.lead ? `<p class="note-lead">${esc(note.lead)}</p>` : '')
          + secs.map((s) => `<div class="note-sec"><div class="note-k">${esc(s.k)}</div>`
            + `<div class="note-t">${esc(s.text)}</div></div>`).join('');
      }
    }
  }

  function renderNews(r) {
    const news = (r.news || []).slice(0, 5);
    const box = $('#read-news');
    if (!box) return;
    box.hidden = !news.length;
    if (!news.length) return;
    box.innerHTML = `<div class="rn-h">相关新闻 · 公开抓取标题</div>`
      + news.map((n) => `<div class="rn-i"><span>${esc((n.time || '').slice(5, 16))}</span>`
        + `<a href="${esc(n.url || '#')}" target="_blank" rel="noopener">${esc(n.title)}</a></div>`).join('');
  }

  function renderHeader(d) {
    $('#hd-week').textContent = `基准 ${d.asof.week_end.slice(5)} 周线`;
    $('#hd-asof').textContent = `宏观 ${d.asof.macro.slice(5)}`;
  }

  /* ---------------------------------------------------- 价格 */
  function renderHero(d) {
    const m = d.market, x = m.xau || {};
    const wk = (d.ranges || []).find((r) => r.k === '本周') || {};
    const candles = d.chart.weekly.candles;
    const cur = candles[candles.length - 1] || [0, 0, 0, 0];
    const last = x.last || cur[1];

    $('#px-last').textContent = num(last, 2);
    const dl = $('#px-delta');
    dl.className = 'delta ' + cls(wk.v);
    dl.textContent = `本周 ${wk.v > 0 ? '▲' : '▼'} ${sign(wk.v, 2, '%')}`;
    $('#px-range').textContent =
      `本周区间 ${num(cur[2], 0)} – ${num(cur[3], 0)} · 距历史高点 ${sign(d.ath.dd, 1, '%')}(${num(d.ath.price, 0)}, ${d.ath.date})`;

    $('#q-gc').textContent = m.gc ? num(m.gc.last, 2) : '—';
    $('#q-autd').textContent = m.autd ? num(m.autd.last, 2) + ' 元/克' : '—';
    const fair = last && m.usdcny ? last * m.usdcny / 31.1035 : null;
    $('#q-fair').textContent = fair ? num(fair, 1) + ' 元/克' : '—';
    $('#q-dxy').textContent = m.dxy ? num(m.dxy.last, 2) : '—';
    $('#q-fx').textContent = m.usdcny ? num(m.usdcny, 4) : '—';
    $('#q-prem').textContent = (m.autd && fair) ? sign((m.autd.last / fair - 1) * 100, 2, '%') : '—';

    const v = d.verdict;
    const badge = $('#verdict-badge');
    badge.textContent = `4周 ${v.w4.direction} ${v.w4.confidence}% · 3月 ${v.m3.direction} ${v.m3.confidence}%`;
    badge.className = 'hero-badge ' + (v.w4.key.startsWith('bear') ? 'bear' : v.w4.key.startsWith('bull') ? 'bull' : 'flat');

    $('#range-row').innerHTML = (d.ranges || []).map((r) =>
      `<span class="chip">${esc(r.k)}<b class="${cls(r.v)}">${sign(r.v, 2, '%')}</b></span>`).join('')
      + `<span class="chip">52 周区间<b>${num(d.ath.lo52, 0)}–${num(d.ath.hi52, 0)}</b></span>`
      + `<span class="chip">周线 RSI<b>${num(d.indicators.weekly.rsi, 1)}</b></span>`;
  }

  /* ---------------------------------------------------- 判断 */
  function renderVerdict(d) {
    const v = d.verdict;
    const fill = (id, val) => { const el = $(id); if (el) el.style.width = Math.max(3, Math.min(100, val)) + '%'; };
    const colorFor = (key) => (key.startsWith('bear') ? '#5fe0b0' : key.startsWith('bull') ? '#ff8a99' : C.gold2);

    $('#v-asof').textContent = `基准:${d.asof.week_end} 周线收盘 · 覆盖 ${d.asof.next_week}`;

    $('#v4-dir').textContent = v.w4.direction;
    $('#v4-dir').style.color = colorFor(v.w4.key);
    $('#v4-conf').textContent = `置信度 ${v.w4.confidence}% · 得分 ${d.scores.total > 0 ? '+' : ''}${d.scores.total} · 信号一致 ${d.scores.agree}/${d.scores.active}`;
    fill('#v4-meter', v.w4.confidence);
    $('#v4-headline').textContent = v.w4.headline;
    $('#v4-target').textContent = `${num(v.w4.target[0], 0)} – ${num(v.w4.target[1], 0)}`;
    $('#v4-inv').textContent = '失效:' + v.w4.invalidate;

    $('#m3-dir').textContent = v.m3.direction;
    $('#m3-dir').style.color = colorFor(v.m3.key);
    $('#m3-conf').textContent = `置信度 ${v.m3.confidence}% · 得分 ${d.scores_monthly.total > 0 ? '+' : ''}${d.scores_monthly.total}`;
    fill('#m3-meter', v.m3.confidence);
    $('#m3-headline').textContent = v.m3.headline;
    $('#m3-target').textContent = `${num(v.m3.target[0], 0)} – ${num(v.m3.target[1], 0)}`;
    $('#m3-inv').textContent = '失效:' + v.m3.invalidate;

    const y1 = v.y1 || {};
    if (y1.direction) {
      $('#y1-dir').textContent = y1.direction;
      $('#y1-dir').style.color = colorFor(y1.key);
      $('#y1-conf').textContent = `置信度 ${y1.confidence}% · 得分 ${d.scores_year.total > 0 ? '+' : ''}${d.scores_year.total}`;
      fill('#y1-meter', y1.confidence);
      $('#y1-headline').textContent = y1.headline;
      $('#y1-target').textContent = `${num(y1.target[0], 0)} – ${num(y1.target[1], 0)}`;
      $('#y1-inv').textContent = '失效:' + y1.invalidate;
    }

    $('#v-bias').textContent = v.bias;
    $('#v-paths').innerHTML = (v.w4.paths || []).map((p) =>
      `<li class="${p.dir > 0 ? 'up' : p.dir < 0 ? 'down' : 'flat'}">${esc(p.cond)} → <b>${esc(p.then)}</b></li>`).join('');

    if (d.conflict) {
      const box = $('#v-conflict');
      if (box) { box.hidden = false; box.textContent = d.conflict; }
    }

    const e = d.next_event;
    if (e) {
      $('#next-ev').hidden = false;
      $('#next-ev').innerHTML = `下一个关键事件 <b>${esc(e.date)} ${esc(e.time_cst || '')}</b> ${esc(e.event)}`
        + ` <span class="ev-imp">${'★'.repeat(Math.max(1, Math.min(5, e.importance || 3)))}</span>`
        + (e.consensus ? `<br>市场预期:${esc(e.consensus)}` : '');
    }
  }

  function renderBrief(d) {
    const b = d.brief;
    if (!b) return;
    const box = $('#brief');
    box.hidden = false;
    const flagTxt = (b.flags || []).map((f) => ({ break_r: '站上决策阻力', break_s: '跌破决策支撑', zone_hit: '进入目标区间' }[f])).filter(Boolean);
    const ev = (b.events || [])[0];
    box.innerHTML = `<span class="bf-k">昨日动态 · ${esc(b.date)}</span>`
      + `<b>${num(b.close, 2)}</b> <span class="${cls(b.chg_pct)}">${sign(b.chg_pct, 2, '%')}</span>`
      + ` · ${esc((b.text || '').replace(/^昨日\([^)]*\)收盘 [^,]*,[^·]*·\s*/, ''))}`
      + (flagTxt.length ? ` <b style="color:#f0c987">${flagTxt.join(' / ')}</b>` : '');
  }

  /* ---------------------------------------------------- 年度视角 */
  function renderYear(d) {
    const y = d.year, st = y.stats;
    $('#year-asof').textContent = `${st.year} 年 · 月线口径`;
    const item = (k, v, n) => `<div class="yg"><div class="yg-k">${k}</div><div class="yg-v">${v}</div><div class="yg-n">${n || ''}</div></div>`;
    const up = (v) => `<span class="${cls(v)}">${sign(v, 1, '%')}</span>`;
    $('#year-grid').innerHTML = [
      item('年内涨跌', up(st.ytd), `${st.open ? num(st.open) : '—'} 开盘`),
      item('年度区间', `${num(st.low)}–${num(st.high)}`, `现价 ${num(st.last)}`),
      item('距历史高点', up(st.dd_ath), `${num(st.ath)}(${st.ath_date})`),
      item('近 5 年分位', `${Math.round((st.range_pos || 0) * 100)}%`, `${num(st.r5_lo)}–${num(st.r5_hi)}`),
      item('过去 12 个月', up(st.mom12), '滚动一年'),
      item('2 年均线', num(st.ma.m24), `6 个月斜率 ${st.ma24_slope > 0 ? '+' : ''}${st.ma24_slope}%`),
      item('2006 以来年化', up(st.cagr), `最大回撤 ${st.maxdd}%`),
      item('去年收盘', num(st.prev_close), `${y.priors.year} 年 · 今年 ${st.year_change >= 0 ? '+' : ''}${st.year_change}%`)
    ].join('');
    const p = y.pivot;
    $('#year-pivot').innerHTML =
      `<span>年度枢轴(去年高低收)</span>`
      + `<span>P <b>${num(p.P)}</b></span>`
      + `<span class="y-r">R1 <b>${num(p.R1)}</b></span><span class="y-r">R2 <b>${num(p.R2)}</b></span>`
      + `<span class="y-s">S1 <b>${num(p.S1)}</b></span><span class="y-s">S2 <b>${num(p.S2)}</b></span>`
      + `<span>月线 MA12 <b>${num(st.ma.m12)}</b> · MA24 <b>${num(st.ma.m24)}</b> · MA60 <b>${num(st.ma.m60)}</b></span>`;
    $('#year-note').textContent = '年度枢轴由去年最高/最低/收盘计算,区间很宽,只作长期参考;12 个月判断以月线结构为主。';
  }

  /* ---------------------------------------------------- 本周变化 */
  function renderChanges(d) {
    $('#changes').innerHTML = (d.week_change || []).map((c) => `
      <div class="chg">
        <span class="chg-k">${esc(c.k)}</span>
        <span class="chg-v ${c.dir > 0 ? 'up' : c.dir < 0 ? 'down' : ''}">${esc(c.v)}</span>
        <span class="chg-n">${esc(c.note || '')}</span>
      </div>`).join('');
  }

  /* ---------------------------------------------------- 图表 */
  function renderChart(d) {
    const data = d.chart[tf];
    const keys = MA_KEYS[tf];
    $('#chart-legend').innerHTML = keys.map((k, i) =>
      `<span><i style="background:${MA_COLORS[i]}"></i>MA${k}</span>`).join('')
      + `<span><i style="background:${C.dull}"></i>布林带</span>`
      + `<span><i style="background:#ff8a99"></i>阻力/支撑</span>`
      + `<span style="margin-left:auto">${tf === 'weekly' ? '周线' : tf === 'monthly' ? '月线' : '日线'} · ${data.dates.length} 根</span>`;

    const s = d.structure;
    $('#trend-tag').innerHTML =
      `周线 <b>${s.weekly.dir === 'up' ? '↑' : s.weekly.dir === 'down' ? '↓' : '→'} ${esc(s.weekly.label)}</b>`
      + ` · 月线 <b>${s.monthly.dir === 'up' ? '↑' : s.monthly.dir === 'down' ? '↓' : '→'} ${esc(s.monthly.label)}</b>`;

    $('#patterns').innerHTML = (d.patterns || []).map((p) =>
      `<span class="pat ${p.dir > 0 ? 'bull' : p.dir < 0 ? 'bear' : ''}" title="${esc(p.desc)}">${esc(p.name)}</span>`).join('')
      || '<span class="pat">暂无显著形态</span>';

    if (!window.echarts) { $('#chart').innerHTML = '<p class="note">图表库加载失败</p>'; return; }
    if (!chart) {
      chart = echarts.init($('#chart'));
      window.addEventListener('resize', () => { chart.resize(); if (radarChart) radarChart.resize(); });
    }
    chart.setOption(buildOption(d, data), true);
    applyZoom(zoomMonths);
  }

  function buildOption(d, data) {
    const L = d.levels, keys = MA_KEYS[tf], dates = data.dates, k = data.candles;
    const pad = window.innerWidth < 700 ? 46 : 58;
    const marks = [];
    (L.resistance || []).forEach((r, i) => marks.push({
      yAxis: r.price,
      label: { show: i === 0, formatter: `${r.label} ${num(r.price, 0)}`, position: 'insideStartTop', color: '#ff8a99', fontSize: 10, distance: 2, backgroundColor: 'rgba(10,12,16,.78)', padding: [1, 3] },
      lineStyle: { color: 'rgba(246,70,93,.5)', type: 'dashed', width: 1 }
    }));
    (L.support || []).forEach((r, i) => marks.push({
      yAxis: r.price,
      label: { show: i === 0, formatter: `${r.label} ${num(r.price, 0)}`, position: 'insideStartBottom', color: '#5fe0b0', fontSize: 10, distance: 2, backgroundColor: 'rgba(10,12,16,.78)', padding: [1, 3] },
      lineStyle: { color: 'rgba(14,203,129,.5)', type: 'dashed', width: 1 }
    }));

    const line = (name, arr, color, w) => ({
      name, type: 'line', data: arr, symbol: 'none', smooth: false,
      lineStyle: { width: w || 1.2, color }, itemStyle: { color },
      emphasis: { disabled: true }, connectNulls: true, z: 3
    });

    const fmtDate = (v) => (tf === 'monthly' ? v.slice(0, 7) : tf === 'weekly' ? v.slice(2, 7) : v.slice(5));

    return {
      animation: false, backgroundColor: 'transparent',
      textStyle: { color: C.muted, fontSize: 10 },
      grid: [
        { left: 8, right: pad, top: 10, height: '54%' },
        { left: 8, right: pad, top: '66%', height: '12%' },
        { left: 8, right: pad, top: '82%', height: '11%' }
      ],
      axisPointer: { link: [{ xAxisIndex: 'all' }], label: { backgroundColor: '#2a3444' } },
      tooltip: {
        trigger: 'axis', confine: true, backgroundColor: 'rgba(13,18,26,.96)',
        borderColor: '#232c3a', textStyle: { color: C.txt, fontSize: 11 },
        axisPointer: { type: 'cross', crossStyle: { color: '#4a5568' }, lineStyle: { color: '#4a5568', type: 'dashed' } },
        formatter(ps) {
          const i = ps[0].dataIndex, c = k[i];
          if (!c) return '';
          const prev = i > 0 ? k[i - 1][1] : c[0];
          const pct = (c[1] / prev - 1) * 100;
          const row = (a, b, col) => `<div style="display:flex;justify-content:space-between;gap:14px">
            <span style="color:#8b96a8">${a}</span><b style="color:${col || C.txt}">${b}</b></div>`;
          let h = `<div style="font-weight:600;margin-bottom:4px">${dates[i]}</div>`;
          h += row('开', num(c[0], 2)) + row('高', num(c[3], 2)) + row('低', num(c[2], 2))
            + row('收', num(c[1], 2)) + row('涨跌', sign(pct, 2, '%'), pct >= 0 ? C.up : C.down);
          keys.forEach((n) => { const v = data.ma[n] && data.ma[n][i]; if (v != null) h += row('MA' + n, num(v, 0)); });
          if (data.rsi[i] != null) h += row('RSI', num(data.rsi[i], 1));
          if (data.macdHist[i] != null) h += row('MACD柱', sign(data.macdHist[i], 1));
          return h;
        }
      },
      xAxis: [0, 1, 2].map((g) => ({
        type: 'category', gridIndex: g, data: dates, boundaryGap: true,
        axisLine: { lineStyle: { color: '#232c3a' } }, axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: g === 2, color: '#5f6b7d', fontSize: 10, formatter: fmtDate },
        axisPointer: { label: { show: g === 2 } }
      })),
      yAxis: [
        { scale: true, gridIndex: 0, position: 'right', axisLine: { show: false }, axisTick: { show: false },
          min: (v) => Math.floor(v.min * 0.97), max: (v) => Math.ceil(v.max * 1.02),
          splitLine: { lineStyle: { color: 'rgba(255,255,255,.05)', type: 'dashed' } },
          axisLabel: { color: '#5f6b7d', fontSize: 10, formatter: (v) => (v >= 1000 ? (v / 1000).toFixed(1) + 'k' : v) } },
        { scale: true, gridIndex: 1, position: 'right', axisLine: { show: false }, axisTick: { show: false },
          splitLine: { show: false }, axisLabel: { show: false } },
        { min: 0, max: 100, gridIndex: 2, position: 'right', axisLine: { show: false }, axisTick: { show: false },
          splitLine: { lineStyle: { color: 'rgba(255,255,255,.04)', type: 'dashed' } },
          axisLabel: { color: '#5f6b7d', fontSize: 9, interval: 1 } }
      ],
      dataZoom: [{ type: 'inside', xAxisIndex: [0, 1, 2], start: 0, end: 100, minValueSpan: 6 },
        { type: 'slider', show: false, xAxisIndex: [0, 1, 2] }],
      series: [
        { name: 'K线', type: 'candlestick', data: k, xAxisIndex: 0, yAxisIndex: 0,
          itemStyle: { color: C.up, color0: C.down, borderColor: C.up, borderColor0: C.down, borderWidth: 1 },
          markLine: { symbol: 'none', silent: true, animation: false, data: marks } },
        ...keys.map((n, i) => line('MA' + n, data.ma[n], MA_COLORS[i], 1.2)),
        line('BOLL上', data.bollUp, C.dull, 0.9),
        line('BOLL下', data.bollLow, C.dull, 0.9),
        { name: 'MACD', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: data.macdHist, barWidth: '60%',
          itemStyle: { color: (p) => (p.value >= 0 ? C.up : C.down) } },
        Object.assign(line('DIF', data.macd, C.gold, 1), { xAxisIndex: 1, yAxisIndex: 1 }),
        Object.assign(line('DEA', data.macdSig, C.blue, 1), { xAxisIndex: 1, yAxisIndex: 1 }),
        Object.assign(line('RSI', data.rsi, C.purple, 1.2), {
          xAxisIndex: 2, yAxisIndex: 2,
          markLine: { symbol: 'none', silent: true, animation: false, label: { show: false },
            data: [{ yAxis: 70, lineStyle: { color: 'rgba(246,70,93,.3)', type: 'dashed', width: 1 } },
                   { yAxis: 30, lineStyle: { color: 'rgba(14,203,129,.3)', type: 'dashed', width: 1 } }] }
        })
      ]
    };
  }

  function applyZoom(months) {
    if (!chart || !DATA) return;
    const data = DATA.chart[tf], n = data.dates.length;
    const bars = months > 0 ? Math.min(n, Math.round(months * PER_MONTH[tf])) : n;
    chart.dispatchAction({ type: 'dataZoom', start: Math.max(0, (1 - bars / n) * 100), end: 100 });
  }

  /* ---------------------------------------------------- 价位 */
  function renderLevels(d) {
    const L = d.levels;
    const rows = [];
    [...L.resistance].reverse().forEach((r) => rows.push(['r', r]));
    rows.push(['now', { price: d.tracking.price, label: '现价' }]);
    L.support.forEach((r) => rows.push(['s', r]));

    $('#lv-body').innerHTML = rows.map(([t, r]) => {
      if (t === 'now') {
        return `<tr><td class="px">${num(r.price, 2)}</td><td>现价</td><td>—</td><td>—</td>
          <td class="basis">最新报价</td><td class="meaning">—</td></tr>`;
      }
      return `<tr class="${t}"><td class="px">${num(r.price, 2)}</td>
        <td>${r.label}<span class="tf">${r.tf}线</span></td>
        <td><span class="stars">${'★'.repeat(r.stars)}${'☆'.repeat(5 - r.stars)}</span></td>
        <td>${sign(r.dist_pct, 2, '%')}</td><td class="basis">${esc((r.basis || []).join(' · '))}</td>
        <td class="meaning">${esc(r.meaning || '')}</td></tr>`;
    }).join('');

    $('#lv-cards').innerHTML = rows.map(([t, r]) => {
      if (t === 'now') {
        return `<div class="lvc now"><div class="lvc-h"><span class="lvc-lb">现价</span><b>${num(r.price, 2)}</b><span class="lvc-d">最新</span></div></div>`;
      }
      return `<div class="lvc ${t}"><div class="lvc-h"><span class="lvc-lb">${r.label}</span><b>${num(r.price, 0)}</b>
        <span class="tf">${r.tf}线</span>
        <span class="stars">${'★'.repeat(r.stars)}${'☆'.repeat(5 - r.stars)}</span>
        <span class="lvc-d ${cls(r.dist_pct)}">${sign(r.dist_pct, 2, '%')}</span></div>
        <div class="lvc-b">${esc((r.basis || []).join(' · '))}</div>
        <div class="lvc-m">${esc(r.meaning || '')}</div></div>`;
    }).join('');

    $('#pivot-row').innerHTML =
      `周线 ATR ${num(d.indicators.weekly.atr, 0)} 美元(${num(d.indicators.weekly.atr_pct, 1)}%)`
      + ` · 周线 RSI ${num(d.indicators.weekly.rsi, 1)}`
      + ` · 月线 RSI ${num(d.indicators.monthly.rsi, 1)}`
      + `　|　中期决策位 R ${num(d.decision.R, 0)} / S ${num(d.decision.S, 0)}`;
  }

  /* ---------------------------------------------------- 打分 */
  function renderScores() {
    const s = scTab === 'weekly' ? DATA.scores : DATA.scores_monthly;
    const colorFor = (k) => (k.startsWith('bear') ? '#5fe0b0' : k.startsWith('bull') ? '#ff8a99' : C.gold2);
    $('#score-bars').innerHTML = s.dims.map((x) => {
      const w = Math.min(50, Math.abs(x.score) / 2);
      const left = x.score >= 0 ? 50 : 50 - w;
      return `<div class="sb-row">
        <span class="sb-name">${x.name} <span style="color:#3f4855">${Math.round(x.weight * 100)}%</span></span>
        <span class="sb-track"><i class="sb-fill ${x.score >= 0 ? 'pos' : 'neg'}" style="left:${left}%;width:${w}%"></i></span>
        <span class="sb-val ${x.score > 0 ? 'ok' : x.score < 0 ? 'no' : ''}">${x.score > 0 ? '+' : ''}${x.score}</span>
      </div>`;
    }).join('') + `<div class="sb-total">合计 <b style="color:${colorFor(s.key)}">${s.total > 0 ? '+' : ''}${s.total}</b>
      · ${esc(s.label)} · ${esc(s.horizon)} · 置信度 ${s.confidence}%</div>`;

    $('#evidence').innerHTML = s.dims.map((x) => `
      <details class="evd">
        <summary>${x.name}维度 · ${x.evidence.length} 条信号
          <span class="e-score ${x.score > 0 ? 'ok' : x.score < 0 ? 'no' : ''}">${x.score > 0 ? '+' : ''}${x.score}</span></summary>
        <ul>${x.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>
      </details>`).join('');

    if (!window.echarts) return;
    if (!radarChart) radarChart = echarts.init($('#radar'));
    radarChart.setOption({
      backgroundColor: 'transparent',
      radar: {
        radius: '60%', center: ['50%', '50%'],
        indicator: s.dims.map((x) => ({ name: x.name, max: 100 })),
        axisName: { color: C.muted, fontSize: 10.5 },
        splitLine: { lineStyle: { color: 'rgba(255,255,255,.07)' } },
        splitArea: { areaStyle: { color: ['rgba(255,255,255,.015)', 'rgba(255,255,255,.03)'] } },
        axisLine: { lineStyle: { color: 'rgba(255,255,255,.07)' } }
      },
      series: [{
        type: 'radar', symbolSize: 3,
        data: [{ value: s.dims.map((x) => (x.score + 100) / 2), name: s.label,
          lineStyle: { color: C.gold, width: 1.6 }, itemStyle: { color: C.gold },
          areaStyle: { color: 'rgba(226,180,92,.16)' } }]
      }]
    }, true);
  }

  /* ---------------------------------------------------- 宏观 */
  function renderMacro(d) {
    $('#macro-asof').textContent = `FRED 截至 ${d.asof.macro} · 变化按 60 日`;
    $('#macro-grid').innerHTML = (d.macro || []).map((m) => `
      <div class="mc"><div class="mc-k">${esc(m.name)}</div>
        <div class="mc-v">${esc(m.value)}<small>${esc(m.unit || '')}</small></div>
        <div class="mc-c"><span class="${cls(parseFloat(m.chg))}">${esc(m.chg)}</span>
          <span style="color:#5f6b7d">${esc(m.span)}</span></div>
        <div class="mc-read">${esc(m.read)}</div></div>`).join('');

  }

  /* ---------------------------------------------------- 参与方资金 */
  function renderParticipants(d) {
    const rows = d.participants || [];
    $('#participants').innerHTML = rows.map((p) => {
      const dirCls = p.dir === 'buy' ? 'up' : p.dir === 'sell' ? 'down' : '';
      return `<div class="prow">
        <div class="pwho">${esc(p.who)}<small>${esc(p.metric || '')}</small></div>
        <div class="pamt ${dirCls}">${esc(p.amount)}<span class="pauto ${p.auto ? 'a' : 'm'}">${p.auto ? '自动' : '人工'}</span></div>
        <div class="pmeta">${esc(p.freq || '')}${p.lag ? ' · 滞后 ' + esc(p.lag) : ''}<br>${esc(p.period || '')}</div>
        ${p.detail ? `<div class="pdet">${esc(p.detail)}</div>` : ''}
      </div>`;
    }).join('') || '<p class="note">暂无资金流数据。</p>';
    $('#flow-note').textContent = '口径不同(吨 / 手)不可直接相加;CFTC 每周五发布、数据截至周二;央行与 ETF 数据滞后 1 周至 2 个月。';
  }

  /* ---------------------------------------------------- 月度复盘 */
  function renderMonthly() {
    const list = DATA.monthly || [];
    if (!list.length) { $('#cycle-body').innerHTML = '<p class="note">样本不足,暂无法归因。</p>'; return; }
    if (moIdx >= list.length) moIdx = 0;
    $('#cy-tabs').innerHTML = list.map((m, i) =>
      `<button class="tab ${i === moIdx ? 'on' : ''}" data-mi="${i}">${esc(m.label)}</button>`).join('');
    Array.from($('#cy-tabs').querySelectorAll('.tab')).forEach((b) => b.addEventListener('click', () => {
      moIdx = Number(b.dataset.mi);
      renderMonthly();
    }));

    const c = list[moIdx];
    const absMax = Math.max(1, ...c.contrib.map((x) => Math.abs(x.value)), Math.abs(c.residual));
    const bar = (name, val) => {
      const w = Math.min(50, Math.abs(val) / absMax * 50);
      const style = val >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%`;
      return `<div class="attr-row"><span class="attr-k">${name}</span>
        <span class="attr-track"><i class="${val >= 0 ? 'pos' : 'neg'}" style="${style}"></i></span>
        <span class="attr-v ${cls(val)}">${val > 0 ? '+' : ''}${val.toFixed(1)}pp</span></div>`;
    };
    const fresh = c.fresh || [];
    $('#cycle-body').innerHTML = `
      <div class="cy-stats">
        <div class="cy-s"><div class="k">当月涨跌</div><div class="v ${cls(c.ret)}">${sign(c.ret, 1, '%')}</div></div>
        <div class="cy-s"><div class="k">价格区间</div><div class="v">${num(c.lo)}–${num(c.hi)}</div></div>
        <div class="cy-s"><div class="k">月内最大回撤</div><div class="v down">${sign(c.mdd, 1, '%')}</div></div>
        <div class="cy-s"><div class="k">模型解释力</div><div class="v">${DATA.attribution.r2}%</div></div>
      </div>
      <div class="attr">
        ${c.contrib.map((x) => bar(x.name + (x.key === 'd_real' ? ` ${c.delta.d_real > 0 ? '+' : ''}${c.delta.d_real.toFixed(2)}pp` : ` ${c.delta.d_dxy > 0 ? '+' : ''}${c.delta.d_dxy.toFixed(1)}%`), x.value)).join('')}
        ${bar('模型合计', c.explained)}
        ${bar('资金/事件', c.residual)}
      </div>
      <p class="note">${esc(DATA.attribution.note)} 当月管理基金净多 ${c.flow_t > 0 ? '+' : ''}${c.flow_t} 吨。</p>
      ${fresh.length ? `<div class="fresh-chips">${fresh.map((f) => `<span>本月新数据:${esc(f.who)} ${esc(String(f.value))}${esc(f.unit || '')}(${esc(f.period || '')})</span>`).join('')}</div>`
        : '<p class="note">本月没有新的央行 / ETF / 实物消费数据(季度口径,等下次发布)。</p>'}
      <div class="cy-drv">${(c.drivers || []).map((x) => `<div class="d"><span>${esc(String(x.date).slice(5))}</span>
        <span class="${x.impact === 'bull' ? 'bias-bull' : x.impact === 'bear' ? 'bias-bear' : ''}">${esc(x.title)}</span></div>`).join('')}</div>
      <div class="cy-concl">${esc(c.conclusion)}</div>`;
  }

  function renderChecks() {
    const rows = DATA.checks || [];
    $('#checks').innerHTML = rows.map((c) => `
      <div class="ck">
        <div class="ck-n">${esc(c.name)}<i>${esc(c.freq)}${c.auto ? ' · 自动' : ' · 人工'}</i></div>
        <div class="ck-a">${esc(c.asof)}${c.age == null ? '' : ` · ${c.age} 天前`}</div>
        <div class="ck-s ${c.status}">${c.status === 'ok' ? '已是最新' : '该更新了'}</div>
      </div>`).join('');
  }

  /* ---------------------------------------------------- 前瞻 */
  const OL_TABS = {
    calendar: { title: '未来事件日历', note: '标「待确认」的日期以官方日历为准;中期视角只需盯 ★★★★ 以上' },
    drivers: { title: '近期驱动(过去 30 天)', note: '按时间倒序,带来源链接' },
    forecasts: { title: '机构观点与目标价', note: '看观点变化(上调/下调)比看单点目标更有用' },
    rumors: { title: '未证实推测', note: '可信度 A=一手数据 / B=主流媒体研报 / C=未具名消息' },
    scenarios: { title: '三情景推演(未来 3 个月)', note: '每周校验:当前价位落在哪个情景' },
    themes: { title: '结构性主题', note: '慢变量,每月检查是否有新信息' }
  };

  function renderOutlook(d) {
    const o = d.outlook || {};
    const t = OL_TABS[olTab] || OL_TABS.calendar;
    let html = `<div class="ol-title">${t.title}<small>${t.note}</small></div>`;
    const empty = (m) => `<p class="note">${m}</p>`;
    const link = (u) => (u ? `<div class="ev-src"><a href="${esc(u)}" target="_blank" rel="noopener">原文</a></div>` : '');

    if (olTab === 'calendar') {
      const ev = (o.calendar || []).slice().sort((a, b) => (a.date || '').localeCompare(b.date || ''));
      html += ev.length ? `<div class="ev">${ev.map((e) => `
        <div class="ev-item">
          <div class="ev-top"><span class="ev-date">${esc(e.date)}${e.time_cst ? ' ' + esc(e.time_cst) : ''}</span>
            <span class="ev-imp">${'★'.repeat(Math.max(1, Math.min(5, e.importance || 3)))}</span>
            ${e.confirmed === false ? '<span class="unconfirmed">待确认</span>' : ''}
            <span class="bias-${e.bias_key || 'neutral'}">${esc(e.bias || '')}</span></div>
          <div class="ev-title">${esc(e.event)}</div>
          ${e.consensus ? `<div class="ev-detail">市场预期:${esc(e.consensus)}</div>` : ''}
          ${e.note ? `<div class="ev-detail">${esc(e.note)}</div>` : ''}
        </div>`).join('')}</div>` : empty('暂无事件。');
    }
    if (olTab === 'drivers') {
      const dr = (o.drivers || []).slice().sort((a, b) => (b.date || '').localeCompare(a.date || ''));
      html += dr.length ? `<div class="ev">${dr.map((x) => `
        <div class="ev-item"><div class="ev-top"><span class="ev-date">${esc(x.date)}</span>
          <span class="bias-${x.impact || 'neutral'}">${x.impact === 'bull' ? '利多' : x.impact === 'bear' ? '利空' : '中性'}</span>
          <span style="margin-left:auto;color:#5f6b7d">${esc(x.source || '')}</span></div>
          <div class="ev-title">${esc(x.title)}</div><div class="ev-detail">${esc(x.detail)}</div>${link(x.url)}</div>`).join('')}</div>`
        : empty('暂无驱动信息。');
    }
    if (olTab === 'forecasts') {
      const fc = o.forecasts || [];
      html += fc.length ? `<div class="ev">${fc.map((f) => `
        <div class="ev-item"><div class="ev-top"><span class="ev-date">${esc(f.institution || '')}</span>
          <span>${esc(f.stance || '')}</span><span style="margin-left:auto;color:#5f6b7d">${esc(f.published || '')}</span></div>
          <div class="ev-title">目标 ${esc(f.target || '—')} <span style="color:#5f6b7d;font-size:11px">${esc(f.horizon || '')}</span></div>
          ${f.note ? `<div class="ev-detail">${esc(f.note)}</div>` : ''}${link(f.url)}</div>`).join('')}</div>`
        : empty('暂无机构观点。');
    }
    if (olTab === 'rumors') {
      const ru = o.rumors || [];
      html += ru.length ? `<div class="ev">${ru.map((r) => `
        <div class="ev-item rumor"><div class="ev-top">
          <span class="conf-${esc(r.confidence || 'C')}">可信度 ${esc(r.confidence || 'C')}</span>
          <span class="unconfirmed">未证实</span><span style="margin-left:auto;color:#5f6b7d">${esc(r.source || '')}</span></div>
          <div class="ev-title">${esc(r.claim)}</div>
          ${r.if_true ? `<div class="ev-detail">若成立:${esc(r.if_true)}</div>` : ''}
          ${r.verify ? `<div class="ev-detail">验证:${esc(r.verify)}</div>` : ''}${link(r.url)}</div>`).join('')}</div>`
        : empty('暂无未证实推测。');
    }
    if (olTab === 'scenarios') {
      html += `<div class="scn">${(o.scenarios || []).map((s) => `
        <div class="scn-card"><div class="scn-head"><span class="scn-name">${esc(s.name)}</span>
          <span class="scn-prob">${Math.round(s.prob)}%</span></div>
          <div class="scn-bar"><i style="width:${Math.max(2, s.prob)}%"></i></div>
          <div class="scn-row"><b>触发</b><span>${esc(s.trigger || '')}</span></div>
          <div class="scn-row"><b>目标</b><span>${esc(s.target || '')}</span></div>
          <div class="scn-row"><b>应对</b><span>${esc(s.action || '')}</span></div></div>`).join('')}</div>`;
    }
    if (olTab === 'themes') {
      const th = o.themes || [];
      html += th.length ? th.map((x) => `
        <div class="theme"><div class="theme-name">${esc(x.name)}</div>
          <div class="theme-desc"><span class="arrow ${x.dir || 'flat'}">${x.dir === 'up' ? '↑' : x.dir === 'down' ? '↓' : '→'}</span>
            ${esc(x.desc || '')}${x.updated ? `<span style="color:#5f6b7d"> · ${esc(x.updated)}</span>` : ''}</div></div>`).join('')
        : empty('暂无主题跟踪。');
    }
    $('#ol-body').innerHTML = html;
  }

  /* ---------------------------------------------------- 复盘 */
  function renderReview() {
    const r = DATA.review[rvTab];
    const isW = rvTab === 'weekly';
    $('#review-stats').innerHTML = `
      <div class="rs"><div class="rs-v">${r.winrate == null ? '—' : r.winrate + '%'}</div>
        <div class="rs-k">${isW ? '4 周方向胜率' : '3 个月方向胜率'}</div></div>
      <div class="rs"><div class="rs-v">${r.hits}/${r.n}</div><div class="rs-k">命中 / 样本</div></div>
      <div class="rs"><div class="rs-v">${isW
        ? (r.avg_bear == null ? '—' : sign(r.avg_bear, 1, '%')) + ' / ' + (r.avg_bull == null ? '—' : sign(r.avg_bull, 1, '%'))
        : (r.winrate12 == null ? '—' : r.winrate12 + '%')}</div>
        <div class="rs-k">${isW ? '看空时 / 看多时的平均 4 周涨跌' : '近 12 期胜率'}</div></div>`;
    $('#rv-body').innerHTML = (r.rows || []).slice().reverse().map((x) => `
      <tr><td>${esc(isW ? x.date.slice(5) : x.date.slice(0, 7))}</td>
        <td style="color:${x.key.startsWith('bear') ? '#5fe0b0' : x.key.startsWith('bull') ? '#ff8a99' : '#8b96a8'}">${esc(x.call)}</td>
        <td>${x.score > 0 ? '+' : ''}${x.score}</td>
        <td class="${cls(x.fwd)}">${x.fwd == null ? '待定' : sign(x.fwd, 1, '%')}</td>
        <td>${x.hit == null ? '—' : x.hit ? '<span class="ok">✓ 命中</span>' : '<span class="no">✗ 偏离</span>'}</td></tr>`).join('');
    $('#review-method').textContent = r.method || '';
  }

  /* ---------------------------------------------------- 交互 */
  $$('#tf-tabs .tab').forEach((b) => b.addEventListener('click', () => {
    $$('#tf-tabs .tab').forEach((x) => x.classList.remove('on'));
    b.classList.add('on');
    tf = b.dataset.tf;
    zoomMonths = tf === 'monthly' ? 0 : tf === 'weekly' ? 36 : 12;
    $$('#zoom-btns button').forEach((x) => x.classList.toggle('on', Number(x.dataset.m) === zoomMonths));
    renderChart(DATA);
  }));
  $$('#zoom-btns button').forEach((b) => b.addEventListener('click', () => {
    $$('#zoom-btns button').forEach((x) => x.classList.remove('on'));
    b.classList.add('on');
    zoomMonths = Number(b.dataset.m);
    applyZoom(zoomMonths);
  }));
  $$('#sc-tabs .tab').forEach((b) => b.addEventListener('click', () => {
    $$('#sc-tabs .tab').forEach((x) => x.classList.remove('on'));
    b.classList.add('on');
    scTab = b.dataset.sc;
    renderScores();
  }));
  $$('#rv-tabs .tab').forEach((b) => b.addEventListener('click', () => {
    $$('#rv-tabs .tab').forEach((x) => x.classList.remove('on'));
    b.classList.add('on');
    rvTab = b.dataset.rv;
    renderReview();
  }));
  $$('#ol-tabs .tab').forEach((b) => b.addEventListener('click', () => {
    $$('#ol-tabs .tab').forEach((x) => x.classList.remove('on'));
    b.classList.add('on');
    olTab = b.dataset.ol;
    renderOutlook(DATA);
  }));

  boot();
})();
