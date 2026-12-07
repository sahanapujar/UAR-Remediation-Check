const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const ROOT = path.join(__dirname, '..');
const T = require(path.join(ROOT, 'data/trip.json'));
const PK = require(path.join(ROOT, 'data/packing.json'));
const TX = require(path.join(ROOT, 'data/texts.json'));

const esc = s => String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const mapUrl = w => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(w);
const mapLink = w => w ? ` <a class="map" href="${esc(mapUrl(w))}">Map</a>` : '';
const money = n => '$' + n;
const days = T.days, D = id => days.find(d => d.id === id);
const planOf = d => d.plan;
const PN = { p1: T.plans[0], p2: T.plans[1] };
const lines = (d) => d.cost.lines.reduce((a, l) => a + l[1], 0);
const bp1 = Object.fromEntries(T.budget.plan1.map(x => [x.day, x.pp]));

const CSS = (font) => `
:root{--ink:#10222b;--p1:#1d4d3c;--p2:#1f7fb0;--p2t:#41b6e6;--gold:#f2a900;--red:#e4002b;--grey:#6b7780;--line:#d6dde1;--soft:#f3f6f7}
*{box-sizing:border-box}
body{font-family:${font};color:var(--ink);font-size:10.5pt;line-height:1.38;margin:0}
h1,h2,h3{margin:0;line-height:1.15}
a{color:inherit;text-decoration:underline;text-decoration-color:#9aa8b0}
.page{break-before:page}.page:first-child{break-before:auto}
.sec-h{font-size:20pt;font-weight:800;margin:0 0 4px;padding-bottom:6px;border-bottom:3px solid var(--c)}
h3.sub{break-after:avoid;font-size:11.5pt;font-weight:800;margin:16px 0 6px;color:var(--c);text-transform:uppercase;letter-spacing:.04em}
.p1{--c:var(--p1)}.p2{--c:var(--p2)}.neutral{--c:var(--ink)}
table{width:100%;border-collapse:collapse;font-size:9.5pt}
thead{display:table-header-group}
th{white-space:nowrap;text-align:left;font-weight:800;font-size:8.5pt;text-transform:uppercase;letter-spacing:.04em;color:#fff;background:var(--c);padding:5px 7px}
td{padding:4px 7px;border-bottom:1px solid var(--line);vertical-align:top}
tr{break-inside:avoid}
tbody tr:nth-child(even) td{background:var(--soft)}
.nw{white-space:nowrap}.r{text-align:right}.b{font-weight:800}
.small{font-size:8.5pt;color:var(--grey)}.it{font-style:italic}
.detail{font-weight:400;color:#33464f;margin-top:1px}
a.map{font-size:8.5pt;font-weight:600;color:var(--c);margin-left:4px}
.tag{display:inline-block;font-size:8pt;font-weight:800;padding:1px 8px;border-radius:99px;text-transform:uppercase;letter-spacing:.04em;border:1.2px solid transparent}
.tag.anchor{background:var(--gold);color:var(--ink)}
.tag.core{background:var(--c);color:#fff}
.tag.flex{background:#fff;color:#55636b;border-color:#8c99a1}
tr.midnight td{border-bottom:1px solid var(--red)}
tr.midnight .t{color:var(--red)}
tr.midnight td:first-child{border-left:4px solid var(--red)}
.band{background:var(--c);color:#fff;padding:16px 20px;border-radius:6px;margin-bottom:12px}
.p2 .band{background:linear-gradient(90deg,var(--p2),#1b6f9b)}
.band .k{font-size:10pt;font-weight:600;letter-spacing:.05em;text-transform:uppercase;opacity:.9}
.band h2{font-size:26px;font-weight:800;margin:3px 0 4px}
.band .tl{font-size:11pt;opacity:.95}
.band .facts{display:flex;gap:28px;margin-top:10px;padding-top:8px;border-top:1px solid rgba(255,255,255,.35);font-size:9.5pt}
.band .facts b{display:block;font-size:8pt;text-transform:uppercase;letter-spacing:.05em;opacity:.8;font-weight:600}
.callouts{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0 4px;break-inside:avoid}.callouts .co{flex:1 1 22%}.cost-co table{font-size:9pt}.cost-co td{padding:2px 6px}
.co{flex:1;border:1.2px solid var(--c);border-radius:6px;padding:8px 10px;break-inside:avoid;font-size:9.5pt}
.co h4{margin:0 0 4px;font-size:8.5pt;text-transform:uppercase;letter-spacing:.05em;color:var(--c)}
.co ul{margin:0;padding-left:15px}
.cost{max-width:340px}
.cost tr.tot td{font-weight:800;border-top:2px solid var(--c);background:#fff}
.cover-title{font-size:40px;font-weight:800;line-height:1.05;margin:6px 0 4px;color:var(--c)}
.cover-sub{font-size:14pt;font-weight:600;margin-bottom:2px}
.cover-dates{font-size:11pt;color:var(--grey);margin-bottom:14px;font-weight:600}
.lead{font-size:11pt;margin:0 0 10px}
.cover-bar{height:8px;background:var(--c);border-radius:4px;margin-bottom:14px}
ul.tight{margin:4px 0;padding-left:18px}ul.tight li{margin:2px 0}
ul.assume{font-size:9pt;color:#33464f;padding-left:16px;margin:4px 0 12px}
.blank{display:inline-block;width:110px;border-bottom:1px solid var(--ink);margin-left:6px}
.bar{height:11px;background:#e6ecef;position:relative;border-radius:2px;width:100%}
.bar i{display:block;height:100%;background:var(--c);border-radius:2px}
.bar u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink);text-decoration:none}
.cols{column-count:2;column-gap:22px}
.grp{break-inside:avoid;margin-bottom:12px}
.grp h4{margin:0 0 4px;font-size:10pt;color:var(--c);border-bottom:1px solid var(--line);padding-bottom:2px}
.it-row{display:flex;gap:6px;padding:2px 0;font-size:9.5pt;break-inside:avoid}
.it-row .bx{flex:none}.it-row .q{flex:none;font-weight:800}
.card{border:1.2px solid var(--c);border-radius:6px;margin-bottom:10px;break-inside:avoid;overflow:hidden}
.card .ch{background:var(--c);color:#fff;padding:6px 10px}
.card .ch b{font-size:11pt}.card .ch div{font-size:8.5pt;opacity:.92}
.card pre{margin:0;padding:8px 10px;font-family:inherit;font-size:9.5pt;white-space:pre-wrap;line-height:1.35}
ol.src{padding-left:20px;font-size:9.5pt}ol.src li{margin:3px 0;break-inside:avoid;word-break:break-word}
.ck{display:flex;gap:8px}
`;

function glance(dayList, planKey) {
  const rows = dayList.map(d => {
    let cost;
    if (d.id === 'd0' || d.id === 'd10') cost = `${money(lines(d))} <span class="small">outside budget</span>`;
    else if (d.plan === 'p1') cost = money(bp1[d.id]);
    else cost = ['A','B','C'].map(o => T.budget.plan2Days[o][d.id]).map(money).join(' / ');
    return `<tr><td class="nw b">${esc(d.label)}</td><td class="nw">${esc(d.dow)} (Day ${d.n})</td><td>${esc(d.title)}</td><td>${esc(d.overnight)}</td><td class="nw r">${cost}</td></tr>`;
  }).join('');
  const hdr = dayList.some(d => d.plan === 'p2') ? 'Est. $ pp (A / B / C)' : 'Est. $ per person';
  return `<table><thead><tr><th>Date</th><th>Day</th><th>Title</th><th>Overnight</th><th class="r">${hdr}</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function cover({ cls, title, sub, dates, lead, dayList, assume = true }) {
  return `<section class="page ${cls}"><div class="cover-bar"></div>
<div class="cover-title">${esc(title)}</div>${sub ? `<div class="cover-sub">${esc(sub)}</div>` : ''}
<div class="cover-dates">${esc(dates)}</div><p class="lead">${esc(lead)}</p>
${assume ? `<ul class="assume">${T.meta.assumptions.map(a => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}
<h3 class="sub">At a glance</h3>${glance(dayList)}</section>`;
}

function crew() {
  const m = T.meta;
  return `<section class="page neutral"><h2 class="sec-h">Crew and rules</h2>
<h3 class="sub">Crew</h3><table><thead><tr><th>Code</th><th>Name</th><th>Role</th></tr></thead><tbody>
${m.crew.map(c => `<tr><td class="b nw">${esc(c.code)}</td><td class="nw">${esc(c.name)}${c.code !== 'D1' ? '<span class="blank"></span>' : ''}</td><td>${esc(c.role)}</td></tr>`).join('')}
</tbody></table>
<h3 class="sub">Driver rules</h3><ul class="tight">${m.driverRules.map(r => `<li>${esc(r)}</li>`).join('')}</ul>
<h3 class="sub">Flex rules</h3><ul class="tight">${m.flexRules.map(r => `<li>${esc(r)}</li>`).join('')}</ul></section>`;
}

function dayPage(d) {
  const p2 = d.plan === 'p2';
  const dt = new Date(d.date + 'T12:00:00');
  const legs = d.legs.length ? `<h3 class="sub">Drives</h3><table><thead><tr><th>From → To</th><th class="r">Miles</th><th>Time</th><th>Driver</th><th>Route</th><th>Note</th></tr></thead><tbody>
${d.legs.map(l => `<tr><td>${esc(l.from)} → ${esc(l.to)}</td><td class="r nw">${esc(l.miles)}</td><td class="nw">${esc(l.time)}</td><td class="b">${esc(l.driver)}</td><td>${esc(l.route)}</td><td>${esc(l.note)}</td></tr>`).join('')}</tbody></table>` : '';
  const sched = d.schedule.map(s => {
    const mid = /midnight/i.test(s.what) && s.tag === 'anchor';
    return `<tr class="${mid ? 'midnight' : ''}"><td class="b nw t">${esc(s.t)}</td><td><div class="b">${esc(s.what)}</div>${s.detail ? `<div class="detail">${esc(s.detail)}</div>` : ''}${s.where ? `<div>${esc(s.where) && ''}<a class="map" style="margin-left:0" href="${esc(mapUrl(s.where))}">Map</a></div>` : ''}</td>
<td class="nw b">${esc(s.driver || '')}</td><td class="nw r">${s.cost != null ? money(s.cost) : ''}</td>${p2 ? `<td class="nw">${esc((s.opt || []).join(' '))}</td>` : ''}<td><span class="tag ${esc(s.tag)}">${esc(s.tag)}</span></td></tr>`;
  }).join('');
  const food = d.food.length ? `<h3 class="sub">Food</h3><table><thead><tr><th>Place</th><th>What to get</th><th>Vegetarian pick</th></tr></thead><tbody>
${d.food.map(f => `<tr><td class="b">${esc(f.name)}${mapLink(f.where)}</td><td>${esc(f.what)}</td><td>${esc(f.veg)}</td></tr>`).join('')}</tbody></table>` : '';
  const co = [['If running late', `<p style="margin:0">${esc(d.skip)}</p>`], ['Bad weather', `<p style="margin:0">${esc(d.backup)}</p>`]];
  if (d.book.length) co.push(['Book ahead', `<ul>${d.book.map(b => `<li>${esc(b)}</li>`).join('')}</ul>`]);
  return `<section class="page ${d.plan}">
<div class="band"><div class="k">Day ${d.n} · ${esc(d.dow)} ${esc(d.label)}</div><h2>${esc(d.title)}</h2><div class="tl">${esc(d.tagline)}</div>
<div class="facts"><div><b>Overnight</b>${esc(d.overnight)}</div><div><b>Driving</b>${esc(d.drive)}</div></div></div>
${legs}
<h3 class="sub">Schedule</h3><table><thead><tr><th>Time</th><th>What</th><th>Driver</th><th class="r">$ pp</th>${p2 ? '<th>Options</th>' : ''}<th>Tag</th></tr></thead><tbody>${sched}</tbody></table>
${food}
${(() => {
  const pd = T.budget.plan2Days, multi = p2 && pd.A[d.id] != null;
  const tot = multi ? ['A', 'B', 'C'].map(o => `<tr class="tot"><td>Option ${o} total (incl. lodging)</td><td class="r nw">${money(pd[o][d.id])}</td></tr>`).join('')
    : `<tr class="tot"><td>Total</td><td class="r nw">${money(lines(d))}</td></tr>`;
  co.push(['Day cost per person', `<table class="cost"><tbody>${d.cost.lines.map(l => `<tr><td>${esc(l[0])}</td><td class="r nw">${money(l[1])}</td></tr>`).join('')}${tot}</tbody></table>${d.cost.note ? `<div class="small it" style="margin-top:4px">${esc(d.cost.note)}</div>` : ''}`]);
  return `<div class="callouts">${co.map(([h, b], i) => `<div class="co${i === co.length - 1 ? ' cost-co' : ''}"><h4>${h}</h4>${b}</div>`).join('')}</div>`;
})()}</section>`;
}

function barRow(label, v, max, extra = '') {
  return `<tr><td class="nw b">${esc(label)}</td><td class="r nw b">${money(v)}</td><td style="width:55%"><div class="bar"><i style="width:${(v / max * 100).toFixed(1)}%"></i><u style="left:${(100 / max * 100).toFixed(1)}%"></u></div></td></tr>`;
}

function budget1() {
  const max = 160;
  return `<section class="page p1"><h2 class="sec-h">Plan 1 budget</h2><p class="small">Per person per day. The vertical marker is the $100 line.</p>
<table><thead><tr><th>Day</th><th class="r">$ pp</th><th>Relative to $100</th></tr></thead><tbody>
${T.budget.plan1.map(x => { const d = D(x.day); return barRow(`${d.label} · ${d.title.split(':')[0]}`, x.pp, max); }).join('')}
<tr><td class="b">Total (d1–d6)</td><td class="r b">${money(T.budget.plan1Total)}</td><td></td></tr>
<tr><td class="b">Average per day</td><td class="r b">${money(T.budget.plan1Avg)}</td><td></td></tr></tbody></table>
<h3 class="sub">Notes</h3><ul class="tight">${T.budget.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></section>`;
}

function budget2() {
  const o = T.plan2Options, b = T.budget;
  return `<section class="page p2"><h2 class="sec-h">Plan 2 budget by option</h2><p class="small">Per person per day, lodging included.</p>
<table><thead><tr><th>Day</th>${o.map(x => `<th class="r">Option ${x.id}</th>`).join('')}</tr></thead><tbody>
${['d7','d8','d9'].map(id => `<tr><td class="b">${esc(D(id).label)} · ${esc(D(id).title.split(':')[0])}</td>${['A','B','C'].map(k => `<td class="r">${money(b.plan2Days[k][id])}</td>`).join('')}</tr>`).join('')}
<tr><td class="b">Plan 2 total</td>${['A','B','C'].map(k => `<td class="r b">${money(b.plan2[k])}</td>`).join('')}</tr>
<tr><td class="b">Trip average, days 1–9</td>${['A','B','C'].map(k => `<td class="r b">${money(b.tripAvg[k])}</td>`).join('')}</tr></tbody></table>
<div class="small it" style="margin-top:5px">${esc(b.plan2DaysNote)}</div>
<h3 class="sub">Notes</h3><ul class="tight">${b.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></section>`;
}

function budgetFull() {
  const max = 220, b = T.budget;
  const bars = [...b.plan1.map(x => [`${D(x.day).label} · ${D(x.day).title.split(':')[0]}`, x.pp])];
  return `<section class="page neutral"><h2 class="sec-h">Budget</h2><p class="small">Per person per day. The vertical marker is the $100 line.</p>
<h3 class="sub">Plan 1</h3><table><thead><tr><th>Day</th><th class="r">$ pp</th><th>Relative to $100</th></tr></thead><tbody>
${bars.map(([l, v]) => barRow(l, v, max)).join('')}
<tr><td class="b">Total (d1–d6)</td><td class="r b">${money(b.plan1Total)}</td><td></td></tr><tr><td class="b">Average per day</td><td class="r b">${money(b.plan1Avg)}</td><td></td></tr></tbody></table>
<h3 class="sub">Plan 2 by option</h3><table><thead><tr><th>Day</th><th class="r">A</th><th class="r">B</th><th class="r">C</th></tr></thead><tbody>
${['d7','d8','d9'].map(id => `<tr><td class="b">${esc(D(id).label)} · ${esc(D(id).title.split(':')[0])}</td>${['A','B','C'].map(k => `<td class="r">${money(b.plan2Days[k][id])}</td>`).join('')}</tr>`).join('')}
<tr><td class="b">Plan 2 total</td>${['A','B','C'].map(k => `<td class="r b">${money(b.plan2[k])}</td>`).join('')}</tr>
<tr><td class="b">Trip average, days 1–9</td>${['A','B','C'].map(k => `<td class="r b">${money(b.tripAvg[k])}</td>`).join('')}</tr></tbody></table>
<div class="small it" style="margin-top:5px">${esc(b.plan2DaysNote)}</div>
<h3 class="sub">Notes</h3><ul class="tight">${b.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></section>`;
}

function booking(filter, cls) {
  const items = T.booking.filter(b => filter.includes(b.plan));
  const both = filter.length > 1;
  return `<section class="page ${cls}"><h2 class="sec-h">Booking checklist</h2>
<table><thead><tr><th></th><th>By</th><th>Task</th>${both ? '<th>Plan</th>' : ''}<th>Link</th></tr></thead><tbody>
${items.map(b => `<tr><td class="b" style="font-size:13pt;line-height:1">☐</td><td class="nw b">${esc(b.by)}</td><td>${esc(b.task)}</td>${both ? `<td class="nw">${b.plan === 'p1' ? 'Plan 1' : 'Plan 2'}</td>` : ''}<td style="word-break:break-all;font-size:8.5pt">${b.link ? `<a href="${esc(b.link)}">${esc(b.link.replace(/^https?:\/\//, ''))}</a>` : ''}</td></tr>`).join('')}</tbody></table></section>`;
}

function packGroups(groups) {
  return groups.map(g => `<div class="grp"><h4>${esc(g.group)}</h4>${g.items.map(i => `<div class="it-row"><span class="bx">☐</span><span><b>${esc(i.item)}</b> <span class="q">× ${esc(i.qty)}</span>${i.note ? `<br><span class="small">${esc(i.note)}</span>` : ''}</span></div>`).join('')}</div>`).join('');
}
function packing(cls, { tips = true, perPerson = true, shared = true }) {
  return `<section class="page ${cls}"><h2 class="sec-h">Packing</h2>
${perPerson ? `<h3 class="sub">Per person</h3><div class="cols">${packGroups(PK.perPerson)}</div>` : ''}
${shared ? `<h3 class="sub">Shared</h3><div class="cols">${packGroups(PK.shared)}</div>` : ''}
<h3 class="sub">Car kit</h3><div class="cols">${packGroups(PK.carKit)}</div>
${tips ? `<h3 class="sub">Snow driving tips</h3><ul class="tight">${PK.snowDrivingTips.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}</section>`;
}

function texts(cls) {
  return `<section class="page ${cls}"><h2 class="sec-h">Group texts</h2><p class="small">Copy, replace [PLAN LINK] and send.</p>
${TX.map(t => `<div class="card"><div class="ch"><b>${esc(t.title)}</b><div>Send to: ${esc(t.sendTo)} · When: ${esc(t.when)}</div></div><pre>${esc(t.body)}</pre></div>`).join('')}</section>`;
}
function nye(cls) {
  return `<section class="page ${cls}"><h2 class="sec-h">New Year's Eve safety</h2><ul class="tight">${T.nyeSafety.map(s => `<li>${esc(s)}</li>`).join('')}</ul></section>`;
}
function weatherRes(cls) {
  return `<section class="page ${cls}"><h2 class="sec-h">Weather and resources</h2><h3 class="sub">Weather</h3>
<table><thead><tr><th>Place</th><th>Expect</th></tr></thead><tbody>${T.meta.weather.map(w => `<tr><td class="b nw">${esc(w.place)}</td><td>${esc(w.detail)}</td></tr>`).join('')}</tbody></table>
<h3 class="sub">Resources</h3><table><thead><tr><th>Resource</th><th>Link</th></tr></thead><tbody>${T.meta.resources.map(r => `<tr><td>${esc(r.name)}</td><td style="word-break:break-all;font-size:8.5pt"><a href="${esc(r.url)}">${esc(r.url.replace(/^https?:\/\//, ''))}</a></td></tr>`).join('')}</tbody></table></section>`;
}
function sources(cls) {
  return `<section class="page ${cls}"><h2 class="sec-h">Sources</h2><ol class="src">${T.sources.map(s => `<li>${esc(s.name)}<br><a class="small" href="${esc(s.url)}">${esc(s.url)}</a></li>`).join('')}</ol><p class="small">${esc(T.sourceNote)}</p></section>`;
}
function options2(cls) {
  const o = T.plan2Options;
  return `<h3 class="sub">Lodging options</h3><table><thead><tr><th>Option</th><th>Nights</th><th>Best fit</th><th>How it works</th><th>Pros</th><th>Cons</th><th class="r">$ pp total / per day</th></tr></thead><tbody>
${o.map(x => `<tr><td class="b nw">${esc(x.id)}: ${esc(x.name)}</td><td class="r">${esc(x.nights)}</td><td>${esc(x.fit)}</td><td>${esc(x.how)}</td><td>${esc(x.pros)}</td><td>${esc(x.cons)}</td><td class="r nw b">~${money(x.totalPP)}<br>~${money(x.perDay)}/day</td></tr>`).join('')}</tbody></table>
<h3 class="sub">Headcount</h3><table><thead><tr><th>People</th><th>Car</th><th>Rooms</th><th>Pick</th></tr></thead><tbody>
${T.headcount.map(h => `<tr><td class="b">${esc(h.people)}</td><td>${esc(h.car)}</td><td>${esc(h.rooms)}</td><td>${esc(h.pick)}</td></tr>`).join('')}</tbody></table>`;
}

const m = T.meta;
const p1Days = days.filter(d => d.plan === 'p1'), p2Days = days.filter(d => d.plan === 'p2');
const p1Range = days.filter(d => ['d0','d1','d2','d3','d4','d5','d6'].includes(d.id));
const p2Range = days.filter(d => ['d7','d8','d9','d10'].includes(d.id));
const p1Cover = cover({ cls: 'p1', title: PN.p1.name, dates: PN.p1.range + ', 2026', lead: PN.p1.summary, dayList: p1Range });
const p2Cover = cover({ cls: 'p2', title: PN.p2.name, dates: PN.p2.range + ', 2026–27', lead: PN.p2.summary, dayList: p2Range });
const p2Section = (p2c) => `<section class="page p2"><div class="cover-bar"></div><h2 class="sec-h" style="font-size:26pt">${esc(PN.p2.name)}</h2><div class="cover-dates">${esc(PN.p2.range)}</div><p class="lead">${esc(PN.p2.summary)}</p>${options2()}</section>`;

const docs = [
  { file: 'Winter-Trip-2026-Full-Plan', name: 'Winter Trip 2026: Full Plan', body: () => [
    cover({ cls: 'neutral', title: m.title, sub: m.subtitle, dates: m.dates, lead: m.lead, dayList: days }), crew(),
    ...days.filter(d => d.plan === 'p1').map(dayPage), p2Section(), ...p2Days.map(dayPage),
    budgetFull(), booking(['p1','p2'], 'neutral'), packing('neutral', {}), texts('neutral'), nye('neutral'), weatherRes('neutral'), sources('neutral')] },
  { file: 'Plan-1-Lake-Superior-Adventure-Dec-24-30', name: 'Plan 1: Lake Superior Adventure, Dec 24-30', body: () => [
    p1Cover, crew(), ...p1Range.map(dayPage), budget1(), booking(['p1'], 'p1'),
    packing('p1', {}), weatherRes('p1'), sources('p1')] },
  { file: 'Plan-2-Chicago-New-Years-Dec-31-Jan-3', name: "Plan 2: Chicago New Year's, Dec 31-Jan 3", body: () => [
    p2Cover, `<section class="page p2"><h2 class="sec-h">Options and headcount</h2>${options2()}</section>`, crew(), ...p2Range.map(dayPage), budget2(),
    booking(['p2'], 'p2'), texts('p2'), nye('p2'), packing('p2', { tips: false, perPerson: true, shared: true }), weatherRes('p2'), sources('p2')] },
];

function html(doc, font, link) {
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${esc(doc.name)}</title>${link ? '<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Overpass:wght@400;600;800&display=swap" rel="stylesheet">' : ''}<style>${CSS(font)}</style></head><body>${doc.body().join('\n')}</body></html>`;
}

(async () => {
  const browser = await chromium.launch();
  let usedFont = null;
  for (const doc of docs) {
    const page = await browser.newPage({ viewport: { width: 816, height: 1056 } });
    let font = "'Overpass','Inter',sans-serif", ok = false, h;
    try {
      h = html(doc, font, true);
      await page.setContent(h, { waitUntil: 'networkidle', timeout: 8000 });
      await page.evaluate(() => document.fonts.ready);
      ok = await page.evaluate(() => document.fonts.check('800 12px Overpass') && [...document.fonts].some(f => f.family.includes('Overpass') && f.status === 'loaded'));
    } catch (e) { ok = false; }
    if (!ok) { font = "'Inter',sans-serif"; h = html(doc, font, false); await page.setContent(h, { waitUntil: 'load' }); await page.evaluate(() => document.fonts.ready); }
    usedFont = ok ? 'Overpass' : 'Inter (fallback)';
    fs.writeFileSync(path.join(__dirname, doc.file + '.html'), h);
    await page.pdf({ path: path.join(ROOT, doc.file + '.pdf'), format: 'Letter', printBackground: true,
      margin: { top: '0.55in', bottom: '0.65in', left: '0.55in', right: '0.55in' }, displayHeaderFooter: true,
      headerTemplate: '<div></div>',
      footerTemplate: `<div style="width:100%;font-size:9px;color:#888;padding:0 0.55in;display:flex;justify-content:space-between;font-family:Arial,sans-serif"><span>${esc(doc.name)}</span><span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>` });
    console.log(doc.file, 'font:', usedFont);
    await page.close();
  }
  await browser.close();
})();
