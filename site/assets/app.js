/* 黄金日报 · 前端渲染(纯原生 JS + ECharts) */
(function () {
  'use strict';

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const num = (v, d = 0) => (v === null || v === undefined || isNaN(v) ? '—'
    : Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }));
  const sign = (v, d = 2, unit = '') => (v === null || v === undefined || isNaN(v) ? '—'
    : (v > 0 ? '+' : '') + Number(v).toFixed(d) + unit);
  const cls = (v) => (v > 0 ? 'up' : v < 0 ? 'down' : '');
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  const COLORS = {
    gold: '#e2b45c', gold2: '#f0cf8c', blue: '#7aa2f7', purple: '#b57edc',
    dull: '#55637a', up: '#f6465d', down: '#0ecb81', grid: 'rgba(255,255,255,.06)',
    txt: '#e9edf4', muted: '#8b96a8', panel: '#111621'
  };

  let DATA = null;
  let chart = null;
  let tf = 'daily';
  let zoomMonths = 12;
  let radarChart = null;

  /* ------------------------------------------------ 数据加载 */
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
      $('#warn').textContent = '数据加载失败:' + err.message + '。正在尝试读取最近一期…';
      try {
        const res2 = await fetch('data/latest.json', { cache: 'no-cache' });
        DATA = await res2.json();
      } catch (e) {
        $('#warn').textContent = '数据加载失败,请稍后刷新。';
        return;
      }
    }
    if (DATA.warn) {
      $('#warn').hidden = false;
      $('#warn').textContent = DATA.warn;
    }
    if (DATA.__error) {
      $('#warn').hidden = false;
      $('#warn').textContent = '今日数据生成异常,以下为最近一次可用数据(' + DATA.quote_date + ')。';
    }
    if (date) {
      $('#warn').hidden = false;
      $('#warn').textContent = '正在查看历史归档:' + DATA.quote_date + '。最新一期请点「归档」→「返回最新」。';
    }
    render();
  }

  /* ------------------------------------------------ 渲染入口 */
  function render() {
    const d = DATA;
    document.title = `黄金日报 ${d.quote_date} · ${d.verdict.direction} ${d.verdict.confidence}%`;
    renderHeader(d);
    renderHero(d);
    renderVerdict(d);
    renderNextEvent(d);
    renderChart(d);
    renderLevels(d);
    renderScores(d);
    renderMacro(d);
    renderOutlook(d);
    renderReview(d);
    $('#disclaimer').textContent = d.disclaimer || '';
    $('#foot-meta').textContent =
      `生成于 ${d.generated_at} · 行情源:新浪财经 / FRED · 指标与结论由固定规则自动计算`;
    $$('.card').forEach((c) => c.classList.remove('loading'));
  }

  function renderHeader(d) {
    $('#hd-date').textContent = d.quote_date + (d.weekend ? ' · 周末休市' : '');
    $('#hd-asof').textContent = '行情截至 ' + (d.asof.spot || '—');
  }

  /* ------------------------------------------------ ① 价格 */
  function renderHero(d) {
    const m = d.market, x = m.xau;
    $('#px-last').textContent = num(x.last, 2);
    const dl = $('#px-delta');
    dl.className = 'delta ' + cls(x.pct);
    dl.textContent = `${x.pct >= 0 ? '▲' : '▼'} ${sign(x.pct, 2, '%')}`;
    $('#px-range').textContent =
      `日内 ${num(x.low, 2)} – ${num(x.high, 2)} · 昨收 ${num(x.prev, 2)}`;

    $('#q-gc').textContent = m.gc ? num(m.gc.last, 2) : '—';
    $('#q-autd').textContent = m.autd ? num(m.autd.last, 2) + ' 元/克' : '—';
    $('#q-fair').textContent = m.cny_g_fair ? num(m.cny_g_fair, 1) + ' 元/克' : '—';
    $('#q-dxy').textContent = m.dxy ? num(m.dxy.last, 2) : '—';
    $('#q-fx').textContent = m.usdcny ? num(m.usdcny, 4) : '—';
    const prem = m.cny_g && m.autd && m.cny_g_fair ? (m.autd.last / m.cny_g_fair - 1) * 100 : null;
    $('#q-prem').textContent = prem === null ? '—' : sign(prem, 2, '%');

    const badge = $('#verdict-badge');
    const k = d.verdict.key;
    badge.textContent = `${d.verdict.direction} · 置信度 ${d.verdict.confidence}%`;
    badge.className = 'hero-badge ' + (k.startsWith('bull') ? 'bull' : k.startsWith('bear') ? 'bear' : 'flat');

    $('#range-row').innerHTML = (d.ranges || []).map((r) =>
      `<span class="chip">${esc(r.k)}<b class="${cls(r.v)}">${sign(r.v, 2, '%')}</b></span>`).join('')
      + `<span class="chip">历史高点 ${num(d.ath.price, 0)}<b>${sign(d.ath.dd, 1, '%')}</b></span>`
      + `<span class="chip">52 周 ${num(d.ath.lo52, 0)}–${num(d.ath.hi52, 0)}</span>`;
  }

  /* ------------------------------------------------ ② 结论 */
  function renderVerdict(d) {
    const v = d.verdict;
    $('#v-dir').textContent = v.direction;
    $('#v-dir').style.color = v.key.startsWith('bear') ? '#5fe0b0'
      : v.key.startsWith('bull') ? '#ff8a99' : COLORS.gold2;
    $('#v-consist').textContent = `五维得分 ${d.scores.total > 0 ? '+' : ''}${d.scores.total} · 信号一致 ${d.scores.consistency.agree}/${d.scores.consistency.total}`;
    $('#v-conf-tag').textContent = `置信度 ${v.confidence}%`;
    $('#v-meter').style.width = Math.max(2, v.confidence) + '%';
    $('#v-headline').textContent = v.headline;
    $('#v-bias').textContent = v.bias;
    $('#v-invalidate').textContent = v.invalidate;

    const L = v.key_levels;
    $('#v-chips').innerHTML = [
      ['R2', L.R2, 'r'], ['R1', L.R1, 'r'],
      ['S1', L.S1, 's'], ['S2', L.S2, 's']
    ].map(([k, val, t]) => `<div class="lc ${t}"><span>${k}</span><b>${num(val, 0)}</b></div>`).join('')
      + d.levels.resistance.slice(0, 1).map((r) => `<div class="lc"><span>R1 强度</span><b>${'★'.repeat(r.stars)}</b></div>`).join('')
      + d.levels.support.slice(0, 1).map((r) => `<div class="lc"><span>S1 强度</span><b>${'★'.repeat(r.stars)}</b></div>`).join('');

    $('#v-paths').innerHTML = (v.paths || []).map((p) =>
      `<li class="${p.dir > 0 ? 'up' : p.dir < 0 ? 'down' : 'flat'}">${esc(p.cond)} → <b>${esc(p.then)}</b></li>`).join('');
  }

  function renderNextEvent(d) {
    const e = d.next_event;
    const box = $('#next-ev');
    if (!e) { box.hidden = true; return; }
    box.hidden = false;
    const stars = '★'.repeat(Math.max(1, Math.min(5, e.importance || 3)));
    box.innerHTML = `下一个关键事件 <b>${esc(e.date)} ${esc(e.time_cst || '')}</b> ${esc(e.event)}`
      + ` <span class="ev-imp">${stars}</span>`
      + (e.consensus ? `<br>市场预期:${esc(e.consensus)}` : '')
      + (e.bias ? `<br>${esc(e.bias)}` : '');
  }

  /* ------------------------------------------------ ③ 图表 */
  function renderChart(d) {
    const data = d.chart[tf];
    $('#chart-legend').innerHTML = [
      ['MA20', COLORS.gold], ['MA60', COLORS.blue], ['MA120', COLORS.purple],
      ['布林带', COLORS.dull], ['阻力/支撑', '#ff8a99']
    ].map(([t, c]) => `<span><i style="background:${c}"></i>${t}</span>`).join('')
      + `<span style="margin-left:auto">${tf === 'daily' ? '日线' : '周线'} · ${data.dates.length} 根</span>`;

    const t = d.trend;
    $('#trend-tag').innerHTML =
      `日线 <b>${t.d.dir === 'up' ? '↑ 偏多' : '↓ 偏空'}</b> · 周线 <b>${t.w.dir === 'up' ? '↑ 偏多' : '↓ 偏空'}</b> · ${esc(t.resonance)}`;

    $('#patterns').innerHTML = (d.patterns || []).map((p) =>
      `<span class="pat ${p.dir > 0 ? 'bull' : p.dir < 0 ? 'bear' : ''}" title="${esc(p.desc)}">${esc(p.name)}</span>`).join('')
      || '<span class="pat">暂无显著形态</span>';

    if (!window.echarts) {
      $('#chart').innerHTML = '<p class="note">图表库加载失败</p>';
      return;
    }
    if (!chart) {
      chart = echarts.init($('#chart'), null, { renderer: 'canvas' });
      window.addEventListener('resize', () => chart.resize());
    }
    chart.setOption(buildOption(d, data), true);
    applyZoom(zoomMonths);
  }

  function buildOption(d, data) {
    const dates = data.dates;
    const k = data.candles;
    const L = d.levels;
    const isMobile = window.innerWidth < 700;
    const rightPad = isMobile ? 46 : 58;

    const markLines = [];
    (L.resistance || []).forEach((r, idx) => markLines.push({
      yAxis: r.price, label: idx === 0 ? undefined : { show: false },
      lineStyle: { color: 'rgba(246,70,93,.55)', type: 'dashed', width: 1 },
      label: { show: idx === 0, formatter: `${r.label} ${num(r.price, 0)}`, position: 'insideStartTop', color: '#ff8a99', fontSize: 10, distance: 2, backgroundColor: 'rgba(10,12,16,.78)', padding: [1, 3] }
    }));
    (L.support || []).forEach((r, idx) => markLines.push({
      yAxis: r.price, label: idx === 0 ? undefined : { show: false },
      lineStyle: { color: 'rgba(14,203,129,.55)', type: 'dashed', width: 1 },
      label: { show: idx === 0, formatter: `${r.label} ${num(r.price, 0)}`, position: 'insideStartBottom', color: '#5fe0b0', fontSize: 10, distance: 2, backgroundColor: 'rgba(10,12,16,.78)', padding: [1, 3] }
    }));

    const line = (name, arr, color, width, dash) => ({
      name, type: 'line', data: arr, symbol: 'none', smooth: false,
      lineStyle: { width: width || 1.2, color, type: dash ? 'dashed' : 'solid' },
      itemStyle: { color }, emphasis: { disabled: true }, z: 3, connectNulls: true
    });

    return {
      animation: false,
      backgroundColor: 'transparent',
      textStyle: { color: COLORS.muted, fontSize: 10 },
      grid: [
        { left: 8, right: rightPad, top: 10, height: '54%' },
        { left: 8, right: rightPad, top: '66%', height: '12%' },
        { left: 8, right: rightPad, top: '82%', height: '11%' }
      ],
      axisPointer: { link: [{ xAxisIndex: 'all' }], label: { backgroundColor: '#2a3444' } },
      tooltip: {
        trigger: 'axis', confine: true, backgroundColor: 'rgba(13,18,26,.96)',
        borderColor: '#232c3a', borderWidth: 1, textStyle: { color: COLORS.txt, fontSize: 11 },
        axisPointer: { type: 'cross', crossStyle: { color: '#4a5568' }, lineStyle: { color: '#4a5568', type: 'dashed' } },
        formatter(params) {
          const i = params[0].dataIndex;
          const c = k[i]; if (!c) return '';
          const prev = i > 0 ? k[i - 1][1] : c[0];
          const pct = (c[1] / prev - 1) * 100;
          const row = (a, b, color) => `<div style="display:flex;justify-content:space-between;gap:14px">
              <span style="color:#8b96a8">${a}</span><b style="color:${color || '#e9edf4'}">${b}</b></div>`;
          let html = `<div style="font-weight:600;margin-bottom:4px">${dates[i]}</div>`;
          html += row('开', num(c[0], 2)) + row('高', num(c[3], 2)) + row('低', num(c[2], 2))
            + row('收', num(c[1], 2)) + row('涨跌', sign(pct, 2, '%'), pct >= 0 ? '#ff8a99' : '#5fe0b0');
          if (data.ma20 && data.ma20[i] != null) html += row('MA20', num(data.ma20[i], 0));
          if (data.ma60 && data.ma60[i] != null) html += row('MA60', num(data.ma60[i], 0));
          if (data.rsi && data.rsi[i] != null) html += row('RSI', num(data.rsi[i], 1));
          if (data.macdHist && data.macdHist[i] != null) html += row('MACD 柱', sign(data.macdHist[i], 1));
          return html;
        }
      },
      xAxis: [0, 1, 2].map((g) => ({
        type: 'category', gridIndex: g, data: dates, boundaryGap: true,
        axisLine: { lineStyle: { color: '#232c3a' } },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: {
          show: g === 2, color: '#5f6b7d', fontSize: 10,
          formatter: (v) => (tf === 'weekly' ? v.slice(2, 7) : v.slice(5))
        },
        axisPointer: { label: { show: g === 2 } }
      })),
      yAxis: [
        {
          scale: true, gridIndex: 0, position: 'right',
          axisLine: { show: false }, axisTick: { show: false },
          splitLine: { lineStyle: { color: 'rgba(255,255,255,.05)', type: 'dashed' } },
          axisLabel: { color: '#5f6b7d', fontSize: 10, formatter: (v) => v >= 1000 ? (v / 1000).toFixed(1) + 'k' : v }
        },
        { scale: true, gridIndex: 1, position: 'right', axisLine: { show: false }, axisTick: { show: false },
          splitLine: { show: false }, axisLabel: { show: false } },
        { min: 0, max: 100, gridIndex: 2, position: 'right', axisLine: { show: false }, axisTick: { show: false },
          splitLine: { lineStyle: { color: 'rgba(255,255,255,.04)', type: 'dashed' } },
          axisLabel: { color: '#5f6b7d', fontSize: 9, interval: 1 } }
      ],
      dataZoom: [
        { type: 'inside', xAxisIndex: [0, 1, 2], start: 0, end: 100, minValueSpan: 8 },
        { type: 'slider', show: false, xAxisIndex: [0, 1, 2] }
      ],
      series: [
        {
          name: 'K线', type: 'candlestick', data: k, xAxisIndex: 0, yAxisIndex: 0,
          itemStyle: {
            color: COLORS.up, color0: COLORS.down,
            borderColor: COLORS.up, borderColor0: COLORS.down, borderWidth: 1
          },
          markLine: {
            symbol: 'none', silent: true, animation: false,
            label: { distance: 4 },
            data: markLines
          }
        },
        line('MA20', data.ma20, COLORS.gold, 1.3),
        line('MA60', data.ma60, COLORS.blue, 1.1),
        line('MA120', data.ma120, COLORS.purple, 1.1),
        line('BOLL上', data.bollUp, COLORS.dull, 0.9, true),
        line('BOLL下', data.bollLow, COLORS.dull, 0.9, true),
        {
          name: 'MACD', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: data.macdHist,
          itemStyle: { color: (p) => (p.value >= 0 ? COLORS.up : COLORS.down) }, barWidth: '60%'
        },
        Object.assign(line('DIF', data.macd, COLORS.gold, 1), { xAxisIndex: 1, yAxisIndex: 1 }),
        Object.assign(line('DEA', data.macdSig, COLORS.blue, 1), { xAxisIndex: 1, yAxisIndex: 1 }),
        Object.assign(line('RSI', data.rsi, COLORS.purple, 1.2), {
          xAxisIndex: 2, yAxisIndex: 2,
          markLine: {
            symbol: 'none', silent: true, animation: false, label: { show: false },
            data: [
              { yAxis: 70, lineStyle: { color: 'rgba(246,70,93,.35)', type: 'dashed', width: 1 } },
              { yAxis: 30, lineStyle: { color: 'rgba(14,203,129,.35)', type: 'dashed', width: 1 } }
            ]
          }
        })
      ]
    };
  }

  function applyZoom(months) {
    if (!chart || !DATA) return;
    const data = DATA.chart[tf];
    const n = data.dates.length;
    let bars = n;
    if (months > 0) bars = Math.min(n, Math.round(months * (tf === 'daily' ? 21 : 4.33)));
    const start = Math.max(0, (1 - bars / n) * 100);
    chart.dispatchAction({ type: 'dataZoom', start, end: 100 });
  }

  /* ------------------------------------------------ ④ 价位 */
  function renderLevels(d) {
    const L = d.levels;
    const rows = [];
    [...L.resistance].reverse().forEach((r) => rows.push(['r', r]));
    rows.push(['now', { price: d.market.xau.last, label: '现价', stars: 0 }]);
    L.support.forEach((r) => rows.push(['s', r]));
    $('#lv-body').innerHTML = rows.map(([type, r]) => {
      if (type === 'now') {
        return `<tr><td class="px">${num(r.price, 2)}</td><td>现价</td><td>—</td><td>—</td>
                <td class="basis">当日/隔夜最新报价</td><td class="meaning">—</td></tr>`;
      }
      return `<tr class="${type}">
        <td class="px">${num(r.price, 2)}</td>
        <td>${r.label}</td>
        <td><span class="stars">${'★'.repeat(r.stars)}${'☆'.repeat(5 - r.stars)}</span></td>
        <td>${sign(r.dist_pct, 2, '%')}</td>
        <td class="basis">${esc((r.basis || []).join(' · '))}</td>
        <td class="meaning">${esc(r.meaning || '')}</td>
      </tr>`;
    }).join('');
    $('#lv-cards').innerHTML = rows.map(([type, r]) => {
      if (type === 'now') {
        return `<div class="lvc now"><div class="lvc-h"><span class="lvc-lb">现价</span><b>${num(r.price, 2)}</b>
          <span class="lvc-d">最新报价</span></div></div>`;
      }
      return `<div class="lvc ${type}">
        <div class="lvc-h"><span class="lvc-lb">${r.label}</span><b>${num(r.price, 2)}</b>
          <span class="stars">${'★'.repeat(r.stars)}${'☆'.repeat(5 - r.stars)}</span>
          <span class="lvc-d ${cls(r.dist_pct)}">${sign(r.dist_pct, 2, '%')}</span></div>
        <div class="lvc-b">${esc((r.basis || []).join(' · '))}</div>
        <div class="lvc-m">${esc(r.meaning || '')}</div></div>`;
    }).join('');
    $('#pivot-row').innerHTML =
      `枢轴点(前一根K线)<b> P ${num(L.pivot.P, 1)}</b> · <b>R1 ${num(L.pivot.R1, 1)}</b> · <b>S1 ${num(L.pivot.S1, 1)}</b>`
      + `　|　ATR(14) ${num(d.indicators.atr, 1)} 美元(${num(d.indicators.atr_pct, 2)}%)`;
  }

  /* ------------------------------------------------ ⑤ 打分 */
  function renderScores(d) {
    const s = d.scores;
    $('#score-total').textContent = `总分 ${s.total > 0 ? '+' : ''}${s.total} · ${s.label}`;

    $('#score-bars').innerHTML = s.dims.map((x) => {
      const w = Math.min(50, Math.abs(x.score) / 2);
      const style = x.score >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%`;
      return `<div class="sb-row">
        <span class="sb-name">${x.name} <span style="color:#3f4855">${Math.round(x.weight * 100)}%</span></span>
        <span class="sb-track"><i class="sb-fill ${x.score >= 0 ? 'pos' : 'neg'}" style="${style}"></i></span>
        <span class="sb-val ${x.score > 0 ? 'ok' : x.score < 0 ? 'no' : ''}">${x.score > 0 ? '+' : ''}${x.score}</span>
      </div>`;
    }).join('');

    $('#evidence').innerHTML = s.dims.map((x) => `
      <details class="evd">
        <summary>${x.name}维度 · ${x.evidence.length} 条信号<span class="e-score ${x.score > 0 ? 'ok' : x.score < 0 ? 'no' : ''}">${x.score > 0 ? '+' : ''}${x.score}</span></summary>
        <ul>${x.evidence.map((e) => `<li>${esc(e.evidence)}</li>`).join('')}</ul>
      </details>`).join('');

    if (!window.echarts) return;
    if (!radarChart) radarChart = echarts.init($('#radar'));
    radarChart.setOption({
      backgroundColor: 'transparent',
      radar: {
        radius: '60%', center: ['50%', '50%'],
        indicator: s.dims.map((x) => { return { name: x.name.replace('情绪资金', '情绪'), max: 100, min: 0 }; }),
        axisName: { color: COLORS.muted, fontSize: 10.5 },
        splitLine: { lineStyle: { color: 'rgba(255,255,255,.07)' } },
        splitArea: { areaStyle: { color: ['rgba(255,255,255,.015)', 'rgba(255,255,255,.03)'] } },
        axisLine: { lineStyle: { color: 'rgba(255,255,255,.07)' } }
      },
      series: [{
        type: 'radar', symbolSize: 3,
        data: [{
          value: s.dims.map((x) => (x.score + 100) / 2),
          name: '维度强度',
          lineStyle: { color: COLORS.gold, width: 1.6 },
          itemStyle: { color: COLORS.gold },
          areaStyle: { color: 'rgba(226,180,92,.16)' }
        }]
      }],
      tooltip: { show: false }
    }, true);
    window.addEventListener('resize', () => radarChart && radarChart.resize());
  }

  /* ------------------------------------------------ ⑥ 宏观 */
  function renderMacro(d) {
    const fr = d.asof.fred;
    $('#macro-asof').textContent = `FRED 数据截至 ${fr}`;
    const f = (d.outlook && d.outlook.flows) || {};
    const flowRows = [
      ['SPDR 黄金 ETF 持仓', f.gld_tonnes, f.gld_note, '日度'],
      ['CFTC 管理基金净多', f.cot, '', '周度'],
      ['央行购金', f.cb_buying, '', '季度/月度']
    ].filter((x) => x[1]);
    $('#flows').innerHTML = flowRows.length ? flowRows.map(([k, v, note, freq]) => `
      <div class="fl">
        <div class="fl-k">${esc(k)}<span>${esc(freq)}</span></div>
        <div class="fl-v">${esc(v)}${note ? ' — ' + esc(note) : ''}</div>
      </div>`).join('') + `<p class="note">资金面数据为人工/周度维护(见 content/outlook.json),非实时。</p>`
      : '<p class="note">资金面数据待补充。</p>';

    $('#macro-grid').innerHTML = (d.macro || []).map((m) => `
      <div class="mc">
        <div class="mc-k">${esc(m.name)}</div>
        <div class="mc-v">${esc(m.value)}<small>${esc(m.unit || '')}</small></div>
        <div class="mc-c"><span class="${cls(parseFloat(m.chg))}">${esc(m.chg)}</span><span style="color:#5f6b7d">${esc(m.span)}</span></div>
        <div class="mc-read">${esc(m.read)}</div>
      </div>`).join('');
  }

  /* ------------------------------------------------ ⑦ 前瞻 */
  const OL_TABS = {
    drivers: { title: '近期驱动(过去 30 天)', note: '按时间倒序,带来源链接' },
    calendar: { title: '未来事件日历', note: '标记「待确认」的日期需以官方日历为准' },
    forecasts: { title: '机构观点与目标价', note: '按发布时间排序,关注观点变化而非单点目标' },
    rumors: { title: '未证实推测(与事实严格分开)', note: '可信度 A=一手数据 / B=主流媒体研报 / C=未具名消息' },
    scenarios: { title: '三情景推演', note: '每日校验:当前价位落在哪个情景' },
    themes: { title: '结构性主题', note: '慢变量,每周检查是否有新信息' }
  };
  let olTab = 'calendar';

  function renderOutlook(d) {
    const o = d.outlook || {};
    const t = OL_TABS[olTab] || OL_TABS.calendar;
    let html = `<div class="ol-title">${t.title}<small>${t.note}</small></div>`;
    const empty = (msg) => `<p class="note">${msg}</p>`;

    if (olTab === 'drivers') {
      const dr = (o.drivers || []).slice().sort((a, b) => (b.date || '').localeCompare(a.date || ''));
      html += dr.length ? `<div class="ev">${dr.map((x) => `
        <div class="ev-item">
          <div class="ev-top">
            <span class="ev-date">${esc(x.date)}</span>
            <span class="bias-${x.impact || 'neutral'}">${x.impact === 'bull' ? '利多' : x.impact === 'bear' ? '利空' : '中性'}</span>
            <span style="margin-left:auto;color:#5f6b7d">${esc(x.source || '')}</span>
          </div>
          <div class="ev-title">${esc(x.title)}</div>
          <div class="ev-detail">${esc(x.detail)}</div>
          ${x.url ? `<div class="ev-src"><a href="${esc(x.url)}" target="_blank" rel="noopener">原文</a></div>` : ''}
        </div>`).join('')}</div>` : empty('暂无驱动信息。');
    }

    if (olTab === 'calendar') {
      const ev = (o.calendar || []).slice().sort((a, b) => (a.date || '').localeCompare(b.date || ''));
      html += ev.length ? `<div class="ev">${ev.map((e) => `
        <div class="ev-item">
          <div class="ev-top">
            <span class="ev-date">${esc(e.date)}${e.time_cst ? ' ' + esc(e.time_cst) : ''}</span>
            <span class="ev-imp">${'★'.repeat(Math.max(1, Math.min(5, e.importance || 3)))}</span>
            ${e.confirmed === false ? '<span class="unconfirmed">待确认</span>' : ''}
            <span class="bias-${e.bias_key || 'neutral'}">${esc(e.bias || '')}</span>
          </div>
          <div class="ev-title">${esc(e.event)}</div>
          ${e.consensus ? `<div class="ev-detail">市场预期:${esc(e.consensus)}</div>` : ''}
          ${e.note ? `<div class="ev-detail">${esc(e.note)}</div>` : ''}
        </div>`).join('')}</div>` : empty('暂无事件,请在 content/outlook.json 维护。');
    }

    if (olTab === 'forecasts') {
      const fc = o.forecasts || [];
      html += fc.length ? `<div class="ev">${fc.map((f) => `
        <div class="ev-item">
          <div class="ev-top">
            <span class="ev-date">${esc(f.institution || '')}</span>
            <span>${esc(f.stance || '')}</span>
            <span style="margin-left:auto;color:#5f6b7d">${esc(f.published || '')}</span>
          </div>
          <div class="ev-title">目标 ${esc(f.target || '—')} <span style="color:#5f6b7d;font-size:11px">${esc(f.horizon || '')}</span></div>
          ${f.note ? `<div class="ev-detail">${esc(f.note)}</div>` : ''}
          ${f.url ? `<div class="ev-src"><a href="${esc(f.url)}" target="_blank" rel="noopener">来源</a></div>` : ''}
        </div>`).join('')}</div>` : empty('暂无机构观点。建议人工维护:机构 / 目标价 / 时间窗口 / 发布日期。');
    }

    if (olTab === 'rumors') {
      const ru = o.rumors || [];
      html += ru.length ? `<div class="ev">${ru.map((r) => `
        <div class="ev-item rumor">
          <div class="ev-top">
            <span class="conf-${esc(r.confidence || 'C')}">可信度 ${esc(r.confidence || 'C')}</span>
            <span class="unconfirmed">未证实</span>
            <span style="margin-left:auto;color:#5f6b7d">${esc(r.source || '')}</span>
          </div>
          <div class="ev-title">${esc(r.claim)}</div>
          ${r.if_true ? `<div class="ev-detail">若成立:${esc(r.if_true)}</div>` : ''}
          ${r.verify ? `<div class="ev-detail">验证方式:${esc(r.verify)}</div>` : ''}
        </div>`).join('')}</div>` : empty('暂无未证实推测。此栏只放"尚未被官方证实"的信息,并注明验证路径。');
    }

    if (olTab === 'scenarios') {
      html += `<div class="scn">${(o.scenarios || []).map((s) => `
        <div class="scn-card">
          <div class="scn-head"><span class="scn-name">${esc(s.name)}</span><span class="scn-prob">${Math.round(s.prob)}%</span></div>
          <div class="scn-bar"><i style="width:${Math.max(2, s.prob)}%"></i></div>
          <div class="scn-row"><b>触发</b><span>${esc(s.trigger || '')}</span></div>
          <div class="scn-row"><b>目标</b><span>${esc(s.target || '')}</span></div>
          <div class="scn-row"><b>应对</b><span>${esc(s.action || '')}</span></div>
        </div>`).join('')}</div>`;
    }

    if (olTab === 'themes') {
      html += (o.themes || []).length ? (o.themes).map((t2) => `
        <div class="theme">
          <div class="theme-name">${esc(t2.name)}</div>
          <div class="theme-desc"><span class="arrow ${t2.dir || 'flat'}">${t2.dir === 'up' ? '↑' : t2.dir === 'down' ? '↓' : '→'}</span> ${esc(t2.desc || '')}
          ${t2.updated ? `<span style="color:#5f6b7d"> · ${esc(t2.updated)}</span>` : ''}</div>
        </div>`).join('') : empty('暂无主题跟踪。');
    }

    $('#ol-body').innerHTML = html;
  }

  /* ------------------------------------------------ ⑧ 复盘 */
  function renderReview(d) {
    const r = d.review || {};
    $('#review-method').textContent = r.method || '';
    const yr = (r.yesterday && r.yesterday.next_pct !== null) ? r.yesterday : null;
    $('#review-stats').innerHTML = `
      <div class="rs"><div class="rs-v">${r.winrate20 == null ? '—' : r.winrate20 + '%'}</div><div class="rs-k">近 20 日胜率</div></div>
      <div class="rs"><div class="rs-v">${r.winrate == null ? '—' : r.winrate + '%'}</div><div class="rs-k">全部 ${r.n} 次命中 ${r.hits}</div></div>
      <div class="rs"><div class="rs-v">${r.sign_acc == null ? '—' : r.sign_acc + '%'}</div><div class="rs-k">方向符号准确率</div></div>`;
    $('#rv-body').innerHTML = (r.rows || []).slice().reverse().map((x) => `
      <tr>
        <td>${esc(x.date.slice(5))}</td>
        <td style="color:${x.key.startsWith('bear') ? '#5fe0b0' : x.key.startsWith('bull') ? '#ff8a99' : '#8b96a8'}">${esc(x.call)}</td>
        <td>${x.score > 0 ? '+' : ''}${x.score}</td>
        <td class="${cls(x.next_pct)}">${x.next_pct == null ? '待定' : sign(x.next_pct, 2, '%')}</td>
        <td>${x.hit == null ? '—' : x.hit ? '<span class="ok">✓ 命中</span>' : '<span class="no">✗ 偏离</span>'}</td>
      </tr>`).join('');
    if (yr) {
      $('#review-stats').insertAdjacentHTML('afterbegin', '');
    }
  }

  /* ------------------------------------------------ 交互 */
  function bind() {
    $$('#tf-tabs .tab').forEach((b) => b.addEventListener('click', () => {
      $$('#tf-tabs .tab').forEach((x) => x.classList.remove('on'));
      b.classList.add('on');
      tf = b.dataset.tf;
      renderChart(DATA);
    }));
    $$('#zoom-btns button').forEach((b) => b.addEventListener('click', () => {
      $$('#zoom-btns button').forEach((x) => x.classList.remove('on'));
      b.classList.add('on');
      zoomMonths = Number(b.dataset.m);
      applyZoom(zoomMonths);
    }));
    $$('#ol-tabs .tab').forEach((b) => b.addEventListener('click', () => {
      $$('#ol-tabs .tab').forEach((x) => x.classList.remove('on'));
      b.classList.add('on');
      olTab = b.dataset.ol;
      renderOutlook(DATA);
    }));
  }

  bind();
  boot();
})();
