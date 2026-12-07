// Inlines ../data/*.json into template.html -> index.html (single file, no fetch).
const fs = require('fs'), path = require('path');
const rd = f => JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', f), 'utf8'));
const data = { trip: rd('trip.json'), packing: rd('packing.json'), texts: rd('texts.json') };
const json = JSON.stringify(data).replace(/<\//g, '<\\/').replace(/<!--/g, '\\u003c!--');
const tpl = fs.readFileSync(path.join(__dirname, 'template.html'), 'utf8');
if (!tpl.includes('{{DATA}}')) throw new Error('placeholder {{DATA}} missing');
const out = tpl.replace('{{DATA}}', () => '<script id="data" type="application/json">' + json + '</script>');
fs.writeFileSync(path.join(__dirname, 'index.html'), out);
console.log('index.html written,', out.length, 'bytes');
