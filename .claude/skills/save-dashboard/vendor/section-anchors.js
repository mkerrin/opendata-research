// Section anchors (save-dashboard skill, step 4): every header or section with an id and a heading gets a
// "#" link to itself, added here rather than in the markup so new sections get one too. The link sits beside
// the heading, not inside it, because some headings are rewritten with textContent, which would remove it.
// Paste this block at the start of the page's <script>, and set P to the page's class prefix.
(() => {
  const P = 'gs';
  for (const sec of document.querySelectorAll('header[id], section[id]')) {
    const h = sec.querySelector('h1, h2');
    if (!h || h.parentElement.classList.contains(`${P}-h`)) continue;
    const wrap = document.createElement('div');
    wrap.className = `${P}-h`;
    const a = document.createElement('a');
    a.className = `${P}-anchor`;
    a.textContent = '#';
    a.href = '#' + sec.id;
    a.title = 'Link to this section';
    a.setAttribute('aria-label', `Link to section ${sec.id}`);
    h.before(wrap);
    wrap.append(h, a);
  }
})();
