// Data file downloads (save-dashboard skill, step 3): makes every <a class="…-dl" data-id="emissions">download CSV</a>
// on the page save that data file, as emissions.csv. The file comes from the copy build_standalone.py puts inside the
// page, so the links work offline and on the web with no extra files. Where there is no such copy (the page run on
// claude.ai), it is written from the loaded rows. A CSV only; a dataset kept as TSV or JSON is saved under its own type.
// Paste this block after the section anchors in the page's <script>, and set P to the page's class prefix.
(() => {
  const P = 'gs';
  dash.onData(() => {
    for (const a of document.querySelectorAll(`a.${P}-dl[data-id]:not([href])`)) {
      const id = a.dataset.id, own = [...document.querySelectorAll('script.dash-data')].find((e) => e.dataset.id === id), D = own ? null : dash.data(id);
      if (!own && D.status !== 'ok') continue;
      const type = own?.dataset.format ?? 'csv';
      a.href = URL.createObjectURL(new Blob([own ? own.textContent : d3.csvFormat(D.data) + '\n'], { type: 'text/plain;charset=utf-8' }));
      a.download = `${id}.${type}`;
    }
  });
})();
