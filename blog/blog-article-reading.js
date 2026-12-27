/* ChenDermatologist article reading UI: meta badges, TOC, scroll memory, font size. */
(function () {
  'use strict';
  var DN = window.DN = window.DN || {};

  // CODE_REVIEW Phase 6 — shared HTML-escape for both TOC renderers
  // (addInlineTOC + the desktop aside TOC). H2 text/id are author content, so
  // this is display-correctness (a heading like "PASI < 10" must not break the
  // list markup), not XSS. No-op for text without & < > ".
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // The enlarge button and the viewer, for the drawings of the article and the injected ones.
  var DIAGRAM_CSS =
    '.dn-med-enlarge,.dn-med-close{font:inherit;font-size:14px;line-height:1.5;padding:10px 14px;min-height:44px;border:1px solid #46607a;border-radius:8px;background:#fff;color:#46607a;cursor:pointer}' +
    '.dn-med-enlarge{align-self:flex-start;position:sticky;left:0;margin-top:12px}' +
    '.dn-med-fig:focus-visible,.dn-med-enlarge:focus-visible,.dn-med-close:focus-visible,.dn-med-viewer-scroll:focus-visible{outline:3px solid #46607a;outline-offset:3px}' +
    '.dn-med-viewer{box-sizing:border-box;width:1000px;max-width:calc(100vw - 32px);max-height:calc(100vh - 32px);padding:16px;border:1px solid #e0dbd1;border-radius:14px;background:#fff;color:#262523}' +
    '.dn-med-viewer::backdrop{background:rgba(15,23,42,.65)}' +
    '.dn-med-viewer-header{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:12px}' +
    '.dn-med-viewer-header h2{margin:0;font-size:18px;line-height:1.5}' +
    '.dn-med-close{flex-shrink:0}' +
    '.dn-med-viewer-scroll{overflow:auto;max-height:calc(100vh - 180px)}' +
    '.dn-med-viewer-scroll svg{display:block;width:960px;max-width:none;height:auto}';

  var diagramViewer;
  var diagramViewerSource;
  var diagramId = 0;

  function diagramLabel(element, zh, en) {
    element.setAttribute('data-zh', zh);
    element.setAttribute('data-en', en);
    element.textContent = document.documentElement.lang.indexOf('en') === 0 ? en : zh;
  }

  function diagramUniqueId() {
    var id;
    do { id = 'dn-med-viewer-' + (++diagramId); } while (document.getElementById(id));
    return id;
  }

  function cloneDiagram(svg) {
    var clone = svg.cloneNode(true);
    var elements = [clone].concat(Array.prototype.slice.call(clone.querySelectorAll('*')));
    var ids = Object.create(null);
    elements.forEach(function (element) {
      if (element.id) {
        var old = element.id;
        element.id = diagramUniqueId();
        ids[old] = element.id;
      }
    });
    // Clones must retain their title, gradient and arrow references without
    // reusing IDs belonging to the original inline diagram.
    elements.forEach(function (element) {
      Array.prototype.slice.call(element.attributes).forEach(function (attr) {
        var value = attr.value;
        if (attr.name === 'aria-labelledby' || attr.name === 'aria-describedby') {
          value = value.replace(/\S+/g, function (id) { return ids[id] || id; });
        } else if (attr.localName === 'href' && value.charAt(0) === '#') {
          value = '#' + (ids[value.slice(1)] || value.slice(1));
        } else if (/^(fill|stroke|filter|clip-path|mask|style|marker-start|marker-mid|marker-end)$/.test(attr.name)) {
          value = value.replace(/url\(\s*(['"]?)#([^)'"\s]+)\1\s*\)/g, function (match, quote, id) {
            return ids[id] ? 'url(#' + ids[id] + ')' : match;
          });
        }
        if (value !== attr.value) element.setAttributeNS(attr.namespaceURI, attr.name, value);
      });
    });
    return clone;
  }

  function enhanceDiagram(figure) {
    var svg = figure.querySelector('svg');
    if (!svg || figure.dataset.diagramViewer) return;
    // Preserve horizontal scrolling and its readable minimum SVG width.
    if (figure.classList.contains('dn-med-fig')) figure.tabIndex = 0;
    if (!window.HTMLDialogElement || typeof HTMLDialogElement.prototype.showModal !== 'function') return;
    figure.dataset.diagramViewer = 'true';
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'dn-med-enlarge';
    diagramLabel(button, '放大圖解', 'Enlarge diagram');
    function openViewer() {
      if (!diagramViewer) {
        var dialog = document.createElement('dialog');
        dialog.className = 'dn-med-viewer';
        var header = document.createElement('div');
        header.className = 'dn-med-viewer-header';
        var title = document.createElement('h2');
        title.id = diagramUniqueId();
        dialog.setAttribute('aria-labelledby', title.id);
        var close = document.createElement('button');
        close.type = 'button';
        close.autofocus = true;
        close.className = 'dn-med-close';
        close.addEventListener('click', function () { dialog.close(); });
        header.appendChild(title);
        header.appendChild(close);
        var viewport = document.createElement('div');
        viewport.className = 'dn-med-viewer-scroll';
        viewport.tabIndex = 0;
        dialog.appendChild(header);
        dialog.appendChild(viewport);
        dialog.addEventListener('keydown', function (event) {
          if (event.key !== 'Tab') return;
          var controls = dialog.querySelectorAll('button, a[href], [tabindex="0"]');
          var first = controls[0];
          var last = controls[controls.length - 1];
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
          }
        });
        dialog.addEventListener('close', function () {
          viewport.textContent = '';
          if (diagramViewerSource && diagramViewerSource.isConnected) diagramViewerSource.focus({ preventScroll: true });
          diagramViewerSource = null;
        });
        document.body.appendChild(dialog);
        diagramViewer = dialog;
      }
      if (diagramViewer.open) return;
      var svgTitle = svg.querySelector('title');
      var caption = figure.querySelector('figcaption');
      diagramViewer.querySelector('h2').textContent = svgTitle ? svgTitle.textContent : (caption ? caption.textContent : '');
      diagramLabel(diagramViewer.querySelector('button'), '關閉', 'Close');
      var viewport = diagramViewer.querySelector('.dn-med-viewer-scroll');
      var big = cloneDiagram(svg);
      big.classList.remove('dn-cut-whole');
      viewport.appendChild(big);
      diagramViewerSource = button;
      diagramViewer.showModal();
      viewport.scrollTop = 0;
      viewport.scrollLeft = 0;
    }
    button.addEventListener('click', openViewer);
    figure.addEventListener('click', function (event) {
      if (event.target.closest('svg') && !event.target.closest('a')) openViewer();
    });
    figure.appendChild(button);
  }

  // Words that run out of the drawing or its box, or into the words beside them (mostly longer
  // translations): the lines of that paragraph are set smaller, together, until they fit. A drawing
  // where that does not help within reason keeps its own sizes.
  function fitWords(svg) {
    var frame = svg.viewBox.baseVal, matrix = svg.getScreenCTM && svg.getScreenCTM();
    if (!matrix || !frame.width || svg.dataset.fitted) return;
    svg.dataset.fitted = 'true';
    var back = matrix.inverse();
    function box(node) {
      var b = node.getBoundingClientRect();
      return { x: back.a * b.left + back.e, X: back.a * b.right + back.e, y: back.d * b.top + back.f, Y: back.d * b.bottom + back.f };
    }
    var groups = {}, items = [];
    Array.prototype.forEach.call(svg.querySelectorAll('text'), function (node) {
      // Turned words (axis titles) are measured differently; tspans with a size of their own stay.
      var own = node.getScreenCTM();
      if (!own || Math.abs(own.b) > 0.01 || !node.textContent.trim() || node.querySelector('[font-size]')) return;
      var at = box(node), size = parseFloat(getComputedStyle(node).fontSize) || 12;
      if (at.X - at.x < 1) return;
      var key = [size, node.getAttribute('x'), node.getAttribute('text-anchor'), Math.round(own.e), node.getAttribute('font-weight')].join('|');
      var group = groups[key] = groups[key] || { size: size, scale: 1, nodes: [], own: node.style.fontSize };
      group.nodes.push(node);
      items.push({ node: node, at: at, first: at, group: group, room: [frame.x, frame.x + frame.width] });
    });
    var rects = Array.prototype.map.call(svg.querySelectorAll('rect'), box);
    items.forEach(function (item) {
      var a = item.at, cx = (a.x + a.X) / 2, high = a.Y - a.y, best = Infinity;
      rects.forEach(function (r) {
        var width = r.X - r.x;
        if (width < 70 || r.Y - r.y < high * 1.3 || cx < r.x || cx > r.X || a.y < r.y - 2 || a.Y > r.Y + 2 || width >= best) return;
        if (a.X - a.x > width * 1.75) return;  // a label over a bar, not words in a box
        best = width;
        item.room = [Math.max(frame.x, r.x + 2), Math.min(frame.x + frame.width, r.X - 2)];
      });
    });
    function crowded() {
      var found = [];
      items.forEach(function (a, i) {
        if (a.at.x < a.room[0] - 0.8 || a.at.X > a.room[1] + 0.8) found.push([a]);
        for (var j = i + 1; j < items.length; j++) {
          var b = items[j], high = Math.min(a.at.Y - a.at.y, b.at.Y - b.at.y);
          if (Math.min(a.at.Y, b.at.Y) - Math.max(a.at.y, b.at.y) > high * 0.45 &&
            Math.min(a.at.X, b.at.X) - Math.max(a.at.x, b.at.x) > 0) found.push([a, b]);
        }
      });
      return found;
    }
    function set(group, scale) {
      group.scale = scale;
      group.nodes.forEach(function (node) {
        if (scale === 1) node.style.fontSize = group.own;
        else node.style.setProperty('font-size', Math.round(group.size * scale * 100) / 100 + 'px');
      });
    }
    var rows = crowded(), stuck = [];
    for (var turn = 0; rows.length && turn < 19; turn++) {
      var changed = [];
      rows.forEach(function (row) {
        row.forEach(function (item) { if (changed.indexOf(item.group) < 0 && item.group.scale > 0.52) changed.push(item.group); });
      });
      if (!changed.length) break;
      changed.forEach(function (group) { set(group, group.scale * 0.965); });
      items.forEach(function (item) { if (changed.indexOf(item.group) >= 0) item.at = box(item.node); });
      rows = crowded();
    }
    rows.forEach(function (row) { row.forEach(function (item) { if (stuck.indexOf(item.group) < 0) stuck.push(item.group); }); });
    stuck.forEach(function (group) { set(group, 1); });
  }

  // Phones: a diagram of independent panels side by side is shown panel under panel, so that its
  // words can be read (10 units of a 680-unit drawing are 5px on a phone). data-cut on the <svg>
  // names the parts, chosen by eye: "top bottom x x; top bottom x", in viewBox units. Everything
  // above, between and below those parts keeps its own line. Tables, charts and flow charts have
  // no data-cut: taken apart they would say something else, so they are only enlarged.
  var CUT_TEXT = 13.5;  // px: the usual words of a drawing grow no larger than this
  function cutDiagram(svg) {
    var spec = svg.getAttribute('data-cut');
    if (!spec || !svg.getScreenCTM || svg.parentNode.querySelector('.dn-cut')) return;
    var bands = spec.split(';').map(function (part) { return part.trim().split(/\s+/).map(Number); });
    var frame = svg.viewBox.baseVal, matrix = svg.getScreenCTM();
    if (!matrix || !frame.width) return;
    var back = matrix.inverse(), leaves = [], sizes = [], fits = true;
    var all = Array.prototype.slice.call(svg.querySelectorAll('*'));
    all.forEach(function (element, index) {
      if (!/^(rect|circle|ellipse|line|path|polygon|polyline|text|image|use)$/.test(element.tagName) ||
        element.closest('defs,marker,clipPath,mask,symbol,pattern')) return;
      var box = element.getBoundingClientRect();
      if (!box.width && !box.height) return;
      var leaf = { index: index, element: element, text: element.tagName === 'text',
        x: back.a * box.left + back.e, y: back.d * box.top + back.f,
        X: back.a * box.right + back.e, Y: back.d * box.bottom + back.f };
      if (leaf.text) sizes.push(parseFloat(getComputedStyle(element).fontSize) || 12);
      // The drawing's own background belongs to no part.
      leaf.back = leaf.X - leaf.x > frame.width * 0.94 && leaf.Y - leaf.y > frame.height * 0.9;
      leaves.push(leaf);
    });
    // Parts in reading order: [top, bottom, left, right].
    var parts = [], y = frame.y, right = frame.x + frame.width;
    // What stands across the whole drawing between the cut bands: one part for each row of it.
    function rows(top, bottom) {
      var row = null, found = [];
      leaves.filter(function (leaf) {
        var middle = (leaf.y + leaf.Y) / 2;
        return !leaf.back && middle >= top && middle < bottom;
      }).sort(function (a, b) { return a.y - b.y; }).forEach(function (leaf) {
        if (row && leaf.y <= row[1]) row[1] = Math.max(row[1], leaf.Y);
        else found.push(row = [leaf.y, leaf.Y, frame.x, right]);
        (row.leaves = row.leaves || []).push(leaf);
      });
      found.forEach(function (row, i) {
        // Words side by side are labels of the drawing above them, not a sentence: they stay with it.
        var labels = row.leaves.length > 1 && row.leaves.every(function (leaf) { return leaf.text; }) &&
          row.leaves.some(function (a) {
            return row.leaves.some(function (b) { return a !== b && a.X <= b.x && Math.min(a.Y, b.Y) - Math.max(a.y, b.y) > (a.Y - a.y) / 2; });
          });
        var above = i && parts[parts.length - 1];
        if (labels && above) above[1] = row[1];
        else parts.push(row);
        if (labels) parts[parts.length - 1].labels = true;
      });
    }
    bands.forEach(function (band) {
      rows(y, band[0]);
      [frame.x].concat(band.slice(2)).forEach(function (x, i, starts) {
        parts.push([band[0], band[1], x, i + 1 < starts.length ? starts[i + 1] : right, true]);
      });
      y = band[1];
    });
    rows(y, frame.y + frame.height);
    var shown = parts.map(function (part) {
      var inside = leaves.filter(function (leaf) {
        var cx = (leaf.x + leaf.X) / 2, cy = (leaf.y + leaf.Y) / 2;
        if (leaf.back || cy < part[0] || cy > part[1] || cx < part[2] || cx >= part[3]) return false;
        // A line that joins two parts has nothing to join once they stand apart.
        if (!leaf.text && (leaf.x < part[2] - 4 || leaf.X > part[3] + 4)) return false;
        leaf.placed = true;
        // Words (a longer translation) that reach into the next part: keep the drawing whole.
        if (leaf.text && part[4] && (leaf.x < part[2] - 1 || leaf.X > part[3] + 1 || leaf.y < part[0] - 3 || leaf.Y > part[1] + 3)) fits = false;
        return true;
      });
      if (!inside.length) return null;
      var words = inside.filter(function (leaf) { return leaf.text; });
      var frames = inside.filter(function (leaf) { return !leaf.text; });
      // Titles, notes and boxed sentences across the drawing are set as text, which wraps.
      if (!part[4] && !part.labels && words.length && (!frames.length || (frames.length === 1 && frames[0].element.tagName === 'rect' &&
        words.every(function (leaf) { return leaf.y >= frames[0].y - 1 && leaf.Y <= frames[0].Y + 1; })))) {
        return { box: frames[0], words: words.sort(function (a, b) { return Math.abs(a.y - b.y) > 3 ? a.y - b.y : a.x - b.x; }) };
      }
      var pad = 6, edge = inside.reduce(function (b, leaf) {
        return [Math.min(b[0], leaf.x), Math.min(b[1], leaf.y), Math.max(b[2], leaf.X), Math.max(b[3], leaf.Y)];
      }, [Infinity, Infinity, -Infinity, -Infinity]);
      return { panel: part[4], keep: inside.map(function (leaf) { return leaf.index; }),
        view: [edge[0] - pad, edge[1] - pad, edge[2] - edge[0] + pad * 2, edge[3] - edge[1] + pad * 2] };
    }).filter(Boolean);
    if (!fits || leaves.some(function (leaf) { return leaf.text && !leaf.placed; })) return;
    sizes.sort(function (a, b) { return a - b; });
    var scale = CUT_TEXT / (sizes[Math.floor(sizes.length / 2)] || 12);
    var title = svg.querySelector('title');
    var stack = document.createElement('div');
    stack.className = 'dn-cut';
    stack.setAttribute('role', 'img');
    stack.setAttribute('aria-label', title ? title.textContent : svg.getAttribute('aria-label') || '');
    shown.forEach(function (part) {
      if (part.words) {
        var note = document.createElement('div');
        note.className = 'dn-cut-note';
        part.words.forEach(function (leaf) {
          var line = document.createElement('div'), look = getComputedStyle(leaf.element);
          line.textContent = leaf.element.textContent;
          line.style.color = look.fill;
          line.style.fontWeight = look.fontWeight;
          note.appendChild(line);
        });
        if (part.box) {
          var skin = getComputedStyle(part.box.element);
          note.classList.add('dn-cut-box');
          if (skin.fill !== 'none') note.style.backgroundColor = skin.fill;
          if (skin.stroke !== 'none') note.style.borderColor = skin.stroke;
        }
        stack.appendChild(note);
        return;
      }
      var copy = cloneDiagram(svg);
      var nodes = Array.prototype.slice.call(copy.querySelectorAll('*'));
      leaves.forEach(function (leaf) { if (part.keep.indexOf(leaf.index) < 0) nodes[leaf.index].remove(); });
      Array.prototype.forEach.call(copy.querySelectorAll('title,desc'), function (node) { node.remove(); });
      ['role', 'aria-labelledby', 'aria-label', 'data-cut', 'data-fitted', 'width', 'height', 'id'].forEach(function (name) { copy.removeAttribute(name); });
      copy.setAttribute('aria-hidden', 'true');
      if (part.panel) copy.classList.add('dn-cut-panel');
      copy.setAttribute('viewBox', part.view.map(function (n) { return Math.round(n * 10) / 10; }).join(' '));
      copy.style.maxWidth = Math.round(part.view[2] * scale) + 'px';
      stack.appendChild(copy);
    });
    svg.classList.add('dn-cut-whole');
    svg.parentNode.insertBefore(stack, svg.nextSibling);
    // Letters are not equally wide at every size: fit the words again at the size they are shown in.
    Array.prototype.forEach.call(stack.querySelectorAll('svg'), fitWords);
  }

  function diagramCss() {
    if (document.getElementById('dn-fig-css')) return;
    var st = document.createElement('style');
    st.id = 'dn-fig-css';
    st.textContent = DIAGRAM_CSS +
      '.dn-fig-zoom svg{cursor:zoom-in}' +
      '.dn-fig-zoom .dn-med-enlarge{display:block;position:static;margin:8px auto 4px;padding:8px 14px;font-size:14px;font-style:normal}' +
      // A mouse reaches the drawing itself; there the button is a quiet line of text.
      '@media (min-width:1024px) and (pointer:fine){.dn-fig-zoom .dn-med-enlarge{min-height:0;padding:2px 6px;border:0;background:none;color:var(--teal-deep);font-size:13px;text-decoration:underline;text-underline-offset:3px}}' +
      '.dn-cut{display:none}' +
      '@media screen and (max-width:640px){.dn-cut-whole{display:none!important}.dn-cut{display:block}' +
      '.dn-cut-note{margin:0 0 12px;padding:0 4px;font-size:13px;line-height:1.6;text-align:center}.dn-cut-note>div+div{margin-top:4px}' +
      '.dn-cut-box{padding:10px 12px;border:1.5px solid transparent;border-radius:10px}' +
      '.dn-cut svg{display:block;width:100%!important;min-width:0!important;height:auto;margin:0 auto 14px!important}}' +
      '@media print{.dn-med-enlarge{display:none}}';
    document.head.appendChild(st);
  }

  // Drawings grow (a button, parts under each other). What is in the middle of the window must stay
  // there, for one the sentence a search result opened the page at, just under a drawing.
  function keepPlace(change) {
    var middle = window.innerHeight / 2, root = document.documentElement;
    var place = window.scrollY > 0 && document.querySelector('article.max-w-3xl');
    if (!place) return change();
    for (var next = place; next;) {
      place = next;
      next = !place.matches('figure,.figure,.fig') && place.querySelector('svg') && Array.prototype.find.call(place.children, function (child) {
        var box = child.getBoundingClientRect();
        return box.height && box.bottom > middle;
      });
    }
    var before = place.getBoundingClientRect().top;
    root.style.overflowAnchor = 'none';  // the browser would move the page a second time
    change();
    window.scrollBy({ top: place.getBoundingClientRect().top - before, behavior: 'instant' });
    requestAnimationFrame(function () { root.style.overflowAnchor = ''; });
  }

  // The drawings written into the article itself.
  DN.enhanceArticleDiagrams = function () { keepPlace(enhanceDrawings); };
  function enhanceDrawings() {
    var drawings = document.querySelectorAll('article.max-w-3xl svg');
    Array.prototype.forEach.call(drawings, function (svg) {
      if (!svg.querySelector('text') || svg.closest('.dn-cut,a,button,#proseEn[style*="none"]') || svg.viewBox.baseVal.width < 400) return;
      var figure = svg.closest('figure,.figure,.fig') || svg.parentElement;
      if (figure.querySelectorAll('svg text').length !== svg.querySelectorAll('text').length) return;
      diagramCss();
      figure.classList.add('dn-fig-zoom');
      enhanceDiagram(figure);
      // Measuring lays the drawing out: one at a time after the text, sooner when it comes near.
      var done = false, near = null;
      function measure() {
        if (done) return;
        done = true;
        if (near) near.disconnect();
        fitWords(svg);
        if (!window.matchMedia) return;
        // Measured only where it is used: a tablet turned to a narrow window cuts it then.
        var phone = window.matchMedia('(max-width: 640px)');
        var cut = function () { if (phone.matches) keepPlace(function () { cutDiagram(svg); }); };
        cut();
        if (phone.addEventListener) phone.addEventListener('change', cut);
      }
      if (!DN.afterLayout) return measure();
      DN.afterLayout(measure);
      if (done || !window.IntersectionObserver) return;
      near = new IntersectionObserver(function (entries) {
        if (entries.some(function (entry) { return entry.isIntersecting; })) measure();
      }, { rootMargin: '400px 0px' });
      near.observe(figure);
    });
  }

  DN.injectMedDiagrams = function () {
    var slug = DN.currentSlug && DN.currentSlug();
    if (!slug) return;
    if (!DN.MED_DIAGRAM_MAP || !DN.medDiagrams) {
      if (!DN._diagramBundleLoading) {
        DN._diagramBundleLoading = new Promise(function (resolve, reject) {
          var s = document.createElement('script');
          s.src = '/blog/blog-diagrams.min.js?v=202612280100';
          s.defer = true;
          s.onload = resolve;
          s.onerror = reject;
          document.head.appendChild(s);
        });
      }
      DN._diagramBundleLoading.then(function () {
        DN.injectMedDiagrams();
      }).catch(function () {});
      return;
    }
    var spec = DN.MED_DIAGRAM_MAP[slug];
    if (!spec || !spec.length) return;
    var article = document.querySelector('article.max-w-3xl');
    if (!article) return;

    // Inject CSS once
    if (!document.getElementById('dn-med-fig-css')) {
      var st = document.createElement('style');
      st.id = 'dn-med-fig-css';
      st.textContent =
        '.dn-med-fig{margin:28px 0;background:#fff;border:1px solid var(--border,#e0dbd1);border-radius:14px;padding:18px;box-shadow:0 4px 14px -8px rgba(15,23,42,.12);min-height:120px;display:flex;flex-direction:column;justify-content:center}' +
        '.dn-med-fig svg{display:block;width:100%;height:auto;max-width:100%}' +
        '.dn-med-fig figcaption{margin-top:10px;font-family:"Noto Sans TC",sans-serif;font-size:12px;color:var(--ink-2,#4d4a45);line-height:1.6;text-align:center;font-style:italic}' +
        '.dn-med-fig-placeholder{min-height:240px;display:flex;align-items:center;justify-content:center;color:var(--muted,#6b675f);font-size:12px;letter-spacing:.16em;text-transform:uppercase;font-family:var(--sans)}' +
        DIAGRAM_CSS;
      document.head.appendChild(st);
    }

    var prose = document.getElementById('proseZh') || article.querySelector('.prose');
    if (!prose) return;
    var h2s = prose.querySelectorAll('h2');

    // R31: lazy-load diagrams via IntersectionObserver — only render SVG when scrolled near
    // Saves ~30-50 KB initial render + reduces main-thread time on slow phones
    var hasIO = 'IntersectionObserver' in window;
    var observer = hasIO ? new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var ph = entry.target;
        var key = ph.dataset.diagramKey;
        var fn = DN.medDiagrams[key];
        if (typeof fn !== 'function') { observer.unobserve(ph); return; }
        var wrap = document.createElement('div');
        wrap.innerHTML = fn();
        var fig = wrap.firstElementChild;
        if (fig && ph.parentNode) {
          fig.dataset.diagramKey = key;
          ph.parentNode.replaceChild(fig, ph);
          enhanceDiagram(fig);
        }
        observer.unobserve(ph);
      });
    }, { rootMargin: '300px 0px' }) : null;

    spec.forEach(function (item) {
      var fn = DN.medDiagrams[item.key];
      if (typeof fn !== 'function') return;
      // Keep both pending and rendered figures identifiable. A second init
      // must not insert another SVG with the same title/description IDs.
      var existing = prose.querySelectorAll('.dn-med-fig');
      for (var i = 0; i < existing.length; i++) {
        if (existing[i].dataset.diagramKey === item.key) return;
      }
      var anchor = h2s[item.after];
      if (!anchor) anchor = h2s[h2s.length - 1] || prose.firstElementChild;
      if (!anchor) return;
      if (hasIO) {
        // Insert lightweight placeholder, lazy-render on scroll
        var ph = document.createElement('figure');
        ph.className = 'dn-med-fig dn-med-fig-placeholder';
        ph.dataset.diagramKey = item.key;
        ph.innerHTML = '<span>· loading diagram ·</span>';
        anchor.parentNode.insertBefore(ph, anchor.nextSibling);
        observer.observe(ph);
      } else {
        var wrap = document.createElement('div');
        wrap.innerHTML = fn();
        var fig = wrap.firstElementChild;
        if (fig) {
          fig.dataset.diagramKey = item.key;
          anchor.parentNode.insertBefore(fig, anchor.nextSibling);
          enhanceDiagram(fig);
        }
      }
    });
  };


  // Reading-information bar (article number, reading time, author link, word
  // count) removed by the author's decision 2026-11-20: only the cover stays
  // above the article. What remains is the engaged-reading tracker.
  DN.addReadingMeta = function () {
    if (DN._readingTracked) return;
    const proseEl = outlineProse();
    if (!proseEl) return;
    const slug = DN.currentSlug();
    DN._readingTracked = true;

    // Mark this article as read — but ONLY when the reader has truly engaged.
    // Threshold: scrolled past ≥ 70% of article body AND spent ≥ 30 seconds on page.
    // Prevents the "open and immediately bounce → counted as read" problem.
    if (slug) {
      var article = document.querySelector('article.max-w-3xl') || document.querySelector('article');
      if (!article) return;
      var activeMs = 0;
      var lastTick = performance.now();
      var wasVisible = !document.hidden;
      var marked = false;
      var THRESHOLD_PCT = 0.70;   // must scroll past 70% of article
      var MIN_DWELL_MS = 30000;   // minimum 30 seconds on page
      function updateActiveTime() {
        var now = performance.now();
        if (wasVisible) activeMs += now - lastTick;
        lastTick = now;
        wasVisible = !document.hidden;
      }
      document.addEventListener('visibilitychange', updateActiveTime);
      function checkProgress() {
        if (marked) return;
        updateActiveTime();
        if (document.hidden || activeMs < MIN_DWELL_MS) return;
        var rect = article.getBoundingClientRect();
        var articleTop = rect.top + window.scrollY;
        var articleHeight = article.scrollHeight;
        var scrolled = window.scrollY + window.innerHeight - articleTop;
        var pct = scrolled / articleHeight;
        if (pct >= THRESHOLD_PCT) {
          marked = true;
          DN.markRead(slug);
          window.removeEventListener('scroll', onScroll);
          document.removeEventListener('visibilitychange', updateActiveTime);
          clearInterval(iv);
          if (typeof gtag === 'function') {
            try { gtag('event', 'article_read_threshold', { slug: slug }); } catch (e) {}
          }
        }
      }
      // Throttle scroll listener
      var ticking = false;
      function onScroll() {
        if (!ticking) {
          requestAnimationFrame(function () { checkProgress(); ticking = false; });
          ticking = true;
        }
      }
      window.addEventListener('scroll', onScroll, { passive: true });
      // Also check on interval (handles short articles where 70% is below fold)
      var iv = setInterval(function () {
        checkProgress();
        if (marked) clearInterval(iv);
      }, 5000);
    }
  };

  // -----------------------------------------------------------------------
  // Inline article TOC ("本篇大綱") + scroll-position memory.
  // Mobile + desktop: inserts a collapsible card at the top of the article
  // listing all H2 headings. Saves scroll position to localStorage and
  // offers a "continue reading" toast if the user reopens the page.
  // -----------------------------------------------------------------------
  function outlineProse() {
    var article = document.querySelector('article');
    if (!article) return null;
    var english = document.documentElement.lang.indexOf('en') === 0;
    var preferred = english ? ['proseEn', 'proseZh'] : ['proseZh'];
    for (var i = 0; i < preferred.length; i++) {
      var candidate = document.getElementById(preferred[i]);
      if (candidate && article.contains(candidate) && candidate.textContent.trim()) return candidate;
    }
    if (article.classList.contains('prose')) return article;
    var children = article.querySelectorAll('.prose');
    for (var j = 0; j < children.length; j++) {
      if (children[j].textContent.trim()) return children[j];
    }
    return null;
  }

  function outlineHeadings(prose) {
    var headings = prose.querySelectorAll('h2');
    if (headings.length < 3) return headings;
    var used = new Set(Array.from(document.querySelectorAll('[id]'), function (element) { return element.id; }));
    headings.forEach(function (heading, index) {
      if (heading.id) return;
      // Preserve the desktop fragments used by older cached article HTML.
      var base = (heading.textContent || '').toLowerCase()
        .replace(/[^\w一-鿿]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || ('h2-' + index);
      var id = base, suffix = 2;
      while (used.has(id)) id = base + '-' + (suffix++);
      used.add(id);
      heading.id = id;
    });
    return headings;
  }

  function trackTOC(section) {
    if (typeof window.gtag !== 'function') return;
    try { window.gtag('event', 'toc_click', { section_id: section }); } catch (e) { /* collector unavailable */ }
  }

  DN.addInlineTOC = function () {
    var existingTOC = document.getElementById('dn-inline-toc');
    if (existingTOC) {
      // Generated links work without JS. Add analytics without replacing
      // native disclosure/anchor behavior or moving the reader's content.
      if (!existingTOC.dataset.dnBound) {
        existingTOC.dataset.dnBound = 'true';
        existingTOC.addEventListener('click', function (event) {
          var link = event.target.closest('a[data-toc-inline]');
          if (link) trackTOC(link.dataset.tocInline);
        });
      }
      return;
    }
    var proseEl = outlineProse();
    if (!proseEl) return;
    var h2s = outlineHeadings(proseEl);
    if (h2s.length < 3) return;

    var details = document.createElement('details');
    details.id = 'dn-inline-toc';
    // This renderer owns its click listener; a second init must not add the
    // delegated static-outline listener too.
    details.dataset.dnBound = 'true';
    details.open = !window.matchMedia('(max-width: 767px)').matches;
    details.style.cssText = 'margin:18px 0 24px;background:linear-gradient(135deg,#f6f7f8 0%,#eef1f4 100%);border:1px solid #b9cbdb;border-radius:14px;padding:0;overflow:hidden';

    var summary = document.createElement('summary');
    summary.style.cssText = 'cursor:pointer;list-style:none;padding:14px 18px;font-size:14px;font-weight:700;color:#46607a;display:flex;align-items:center;justify-content:space-between;gap:8px;user-select:none';
    summary.innerHTML =
      '<span style="display:inline-flex;align-items:center;gap:8px">' +
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
          '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/>' +
          '<line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>' +
        '</svg>' +
        '<span data-zh="本篇大綱" data-en="In this article">' +
        (document.documentElement.lang.startsWith('en') ? 'In this article' : '本篇大綱') + '</span>' +
        '<span data-zh="· ' + h2s.length + ' 段" data-en="· ' + h2s.length + ' sections" style="font-size:12px;font-weight:600;color:#46607a;opacity:.7">· ' +
        h2s.length + (document.documentElement.lang.startsWith('en') ? ' sections' : ' 段') + '</span>' +
      '</span>' +
      '<span data-toc-state style="font-size:12px;color:#46607a">' +
      (details.open ? '收合' : '展開') + '</span>';
    details.appendChild(summary);
    function updateTOCState() {
      var state = summary.querySelector('[data-toc-state]');
      var zh = details.open ? '收合' : '展開';
      var en = details.open ? 'Collapse' : 'Expand';
      state.setAttribute('data-zh', zh);
      state.setAttribute('data-en', en);
      state.textContent = document.documentElement.lang.startsWith('en') ? en : zh;
    }
    details.addEventListener('toggle', updateTOCState);
    updateTOCState();

    var ol = document.createElement('ol');
    ol.style.cssText = 'list-style:none;counter-reset:toc;padding:4px 18px 14px;margin:0;display:flex;flex-direction:column;gap:2px';
    h2s.forEach(function (h, i) {
      var li = document.createElement('li');
      li.style.cssText = 'counter-increment:toc;position:relative;padding:5px 4px 5px 32px';
      li.innerHTML =
        '<span style="position:absolute;left:0;top:5px;width:24px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;color:#46607a;background:#fff;border:1px solid #b9cbdb;border-radius:6px">' + (i + 1) + '</span>' +
        '<a href="#' + esc(h.id) + '" data-toc-inline="' + esc(h.id) + '" style="display:block;color:var(--ink-2);text-decoration:none;font-size:14px;line-height:1.6;font-weight:500">' + esc(h.textContent || ('Section ' + (i + 1))) + '</a>';
      ol.appendChild(li);
    });
    details.appendChild(ol);

    // Insert at the top of <article> (before the first .prose block content)
    var articleEl = document.querySelector('article');
    if (articleEl && articleEl.firstElementChild) {
      // Place after the H1 if present, else before the first prose block
      var h1 = articleEl.querySelector('h1');
      if (h1 && h1.parentNode) {
        h1.parentNode.insertBefore(details, h1.nextSibling);
      } else {
        articleEl.insertBefore(details, articleEl.firstElementChild);
      }
    } else {
      proseEl.parentNode.insertBefore(details, proseEl);
    }

    // Smooth scroll on link click
    ol.addEventListener('click', function (e) {
      var a = e.target.closest('a[data-toc-inline]');
      if (!a) return;
      e.preventDefault();
      var id = a.dataset.tocInline;
      var target = document.getElementById(id);
      if (target) {
        var top = target.getBoundingClientRect().top + window.pageYOffset - 80;
        window.scrollTo({ top: top, behavior: 'smooth' });
        history.pushState(null, '', '#' + id);
        trackTOC(id);
      }
    });
  };

  // Save scroll position with localStorage; offer "continue reading" toast
  DN.bindScrollMemory = function () {
    var slug = DN.currentSlug();
    if (!slug) return;
    var proseEl = outlineProse();
    if (!proseEl) return;
    var KEY = 'dn:scroll:' + slug;
    var MAX_AGE_MS = 14 * 24 * 60 * 60 * 1000; // 14 days

    function saveNow() {
      try {
        var docH = document.documentElement.scrollHeight - window.innerHeight;
        if (docH < 100) return;
        var y = window.pageYOffset;
        var pct = Math.min(100, Math.max(0, Math.round((y / docH) * 100)));
        // Only save meaningful positions
        if (pct < 3 || pct > 97) {
          localStorage.removeItem(KEY);
          return;
        }
        // Find nearest H2 above current position for label
        var h2s = proseEl.querySelectorAll('h2[id]');
        var nearest = null;
        var nearestIdx = 0;
        for (var i = 0; i < h2s.length; i++) {
          var top = h2s[i].getBoundingClientRect().top + window.pageYOffset;
          if (top <= y + 120) { nearest = h2s[i]; nearestIdx = i; }
          else break;
        }
        var data = {
          y: y,
          pct: pct,
          ts: Date.now(),
          h2: nearest ? (nearest.textContent || '').slice(0, 40) : '',
          h2i: nearestIdx
        };
        localStorage.setItem(KEY, JSON.stringify(data));
      } catch (e) { /* quota etc. */ }
    }

    var saveTimer = null;
    window.addEventListener('scroll', function () {
      if (saveTimer) clearTimeout(saveTimer);
      saveTimer = setTimeout(saveNow, 500);
    }, { passive: true });
    window.addEventListener('beforeunload', saveNow);
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden') saveNow();
    });

    // Restore prompt
    function forgetSavedPosition() {
      try { localStorage.removeItem(KEY); } catch (e) { /* storage unavailable */ }
    }
    function maybePrompt() {
      // Don't prompt if user navigated to an anchor
      if (window.location.hash) return;
      var raw;
      try { raw = localStorage.getItem(KEY); } catch (e) { return; }
      if (!raw) return;
      var data;
      try { data = JSON.parse(raw); } catch (e) { forgetSavedPosition(); return; }
      if (!data || Array.isArray(data) || !Number.isFinite(data.y) || data.y <= 0 ||
          !Number.isInteger(data.pct) || data.pct < 0 || data.pct > 100 ||
          !Number.isFinite(data.ts) || data.ts <= 0 || data.ts > Date.now() ||
          (data.h2 !== undefined && typeof data.h2 !== 'string')) {
        forgetSavedPosition(); return;
      }
      if (Date.now() - data.ts > MAX_AGE_MS) { forgetSavedPosition(); return; }
      if (data.pct < 5 || data.pct > 95) return;

      var toast = document.createElement('div');
      toast.id = 'dn-resume-toast';
      toast.style.cssText =
        'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:9999;' +
        'background:#fff;border:1px solid #b9cbdb;border-radius:14px;' +
        'box-shadow:0 18px 40px -16px rgba(70,96,122,.35),0 4px 10px rgba(15,23,42,.08);' +
        'padding:14px 18px;display:flex;align-items:center;gap:14px;flex-wrap:wrap;' +
        'max-width:calc(100vw - 32px);font-size:14px;color:var(--ink);' +
        'animation:dn-toast-in .35s cubic-bezier(.2,.7,.3,1)';
      var label = data.h2 ? '「' + esc(data.h2) + '」' : '';  // CODE_REVIEW Phase 6 — escape stored H2 text
      toast.innerHTML =
        '<div style="display:flex;align-items:center;gap:10px;flex:1;min-width:200px">' +
          '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#46607a" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
            '<path d="M21 12a9 9 0 1 1-9-9c2.5 0 4.8 1 6.5 2.6L21 8"/><path d="M21 3v5h-5"/>' +
          '</svg>' +
          '<div style="line-height:1.5">' +
            '<div style="font-weight:700;color:#46607a">上次讀到 ' + data.pct + '%</div>' +
            (label ? '<div style="font-size:12px;color:var(--ink-2);margin-top:2px">' + label + '</div>' : '') +
          '</div>' +
        '</div>' +
        '<div style="display:flex;gap:8px;flex-shrink:0">' +
          '<button type="button" data-resume-yes style="padding:7px 14px;border-radius:9999px;background:#46607a;color:#fff;border:0;font-weight:700;font-size:12px;cursor:pointer">繼續閱讀</button>' +
          '<button type="button" data-resume-no style="padding:7px 12px;border-radius:9999px;background:#fff;color:var(--ink-2);border:1px solid var(--border);font-weight:600;font-size:12px;cursor:pointer">從頭開始</button>' +
        '</div>';
      // Inject keyframes once
      if (!document.getElementById('dn-resume-style')) {
        var st = document.createElement('style');
        st.id = 'dn-resume-style';
        st.textContent = '@media (max-width:767px){#dn-resume-toast{bottom:calc(76px + env(safe-area-inset-bottom)) !important}}' +  // above the bottom bar
          '@keyframes dn-toast-in{from{opacity:0;transform:translate(-50%,16px)}to{opacity:1;transform:translate(-50%,0)}}';
        document.head.appendChild(st);
      }
      document.body.appendChild(toast);

      function dismiss() { if (toast.parentNode) toast.parentNode.removeChild(toast); }
      toast.querySelector('[data-resume-yes]').addEventListener('click', function () {
        window.scrollTo({ top: data.y, behavior: 'smooth' });
        dismiss();
        if (typeof window.gtag === 'function') {
          try { window.gtag('event', 'resume_reading', { slug: slug, pct: data.pct }); } catch (e) {}
        }
      });
      toast.querySelector('[data-resume-no]').addEventListener('click', function () {
        try { localStorage.removeItem(KEY); } catch (e) {}
        dismiss();
      });
      // Auto-dismiss after 12s
      setTimeout(function () { if (toast.parentNode) toast.style.opacity = '0', setTimeout(dismiss, 350); }, 12000);
    }
    // Slight delay so layout settles
    setTimeout(maybePrompt, 600);
  };

  // -----------------------------------------------------------------------
  // Floating sidebar TOC for desktop (≥1280px). Generated from <h2 id="">
  // inside #proseZh. Smooth-scrolls, highlights current section.
  // -----------------------------------------------------------------------
  DN.addFloatingTOC = function () {
    // Article max-width is 48rem (768px). TOC needs ~180px width + ~40px gap on each side.
    // Minimum viewport: 768 + 2*(180+40) = 1208px. We use 1180 for safety.
    const TOC_MIN_WIDTH = 1180;
    if (window.innerWidth < TOC_MIN_WIDTH) return;
    const proseEl = outlineProse();
    if (!proseEl) return;
    const h2s = outlineHeadings(proseEl);
    if (h2s.length < 3) return;
    if (document.getElementById('dn-toc-float')) return;

    // Responsive sizing — width and font scale with viewport so TOC never
    // overlaps article content even on 1180-1400px screens.
    //   width:  clamp(150px, 14vw, 210px)  → 165px @ 1180vw, 196px @ 1400vw, 210px @ 1500+
    //   font:   clamp(11px, 0.95vw, 13px)  → ~11.2px small, 13px wide
    //   left:   keep TOC's right edge ≥ 30px from article's left edge.
    //           article left edge = 50% - 384px (max-w-3xl/2). TOC right edge = left + width.
    //           So  left = 50% - 384 - 30 - width  → use clamp(8px, ..., 100px) safety floor.
    const aside = document.createElement('aside');
    aside.id = 'dn-toc-float';
    aside.style.cssText = [
      'position:fixed',
      'left:max(8px, calc(50% - 360px - clamp(160px, 16vw, 230px) - 24px))',
      'top:clamp(96px, 12vh, 140px)',
      'width:clamp(160px, 16vw, 230px)',
      'max-height:calc(100vh - 160px)',
      'overflow-y:auto',
      'padding:0 14px 0 0',
      'border-right:1px solid var(--border)',
      'font-size:14px',
      'line-height:1.6',
      'z-index:30'
    ].join(';');
    let html = '<div style="font-size:12px;letter-spacing:.06em;color:var(--muted);font-weight:700;margin-bottom:8px" data-zh="本篇大綱" data-en="In this article">本篇大綱</div><ul style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:3px" id="dn-toc-list">';
    h2s.forEach(function (h, i) {
      const txt = (h.textContent || ('Section ' + (i + 1))).trim();
      html += '<li><a href="#' + esc(h.id) + '" data-toc="' + esc(h.id) + '" style="display:block;padding:5px 0;color:var(--muted);text-decoration:none">' + esc(txt) + '</a></li>';
    });
    html += '</ul>';
    aside.innerHTML = html;
    document.body.appendChild(aside);

    // Active section tracking via IntersectionObserver
    const links = aside.querySelectorAll('a[data-toc]');
    function setActive(id) {
      links.forEach(function (l) {
        const active = l.dataset.toc === id;
        l.style.color = active ? 'var(--ac)' : 'var(--muted)';
        l.style.fontWeight = active ? '700' : '';
        if (active) l.setAttribute('aria-current', 'true'); else l.removeAttribute('aria-current');
      });
    }
    const hasIO = typeof window.IntersectionObserver === 'function';
    if (hasIO) {
      const io = new IntersectionObserver(function (entries) {
        const visible = entries.filter(function (e) { return e.isIntersecting; });
        if (visible.length) setActive(visible[0].target.id);
      }, { rootMargin: '-30% 0px -50% 0px' });
      h2s.forEach(function (h) { io.observe(h); });
    }

    // 2026-05-08 — Auto-hide floating TOC when user scrolls into article-end zone
    // (author bio / mag-footer). Without this the TOC stays visible
    // and overlaps the dark site footer's brand text. Use IntersectionObserver
    // on the article's last sibling (related/author/footer) so we
    // restore correctly when scrolling back up.
    aside.style.transition = 'opacity .25s, visibility .25s';
    aside.style.willChange = 'opacity';
    var hideAnchor = document.querySelector('#dn-author-bio, footer.mag-footer, footer');
    if (!hideAnchor && hasIO) {
      // The author bio hasn't been injected yet at this moment; defer the
      // observer wiring. Observe the document body for additions, then attach.
      var attachObs = new MutationObserver(function () {
        var el = document.querySelector('#dn-author-bio, footer.mag-footer, footer');
        if (el) {
          attachObs.disconnect();
          attachHide(el);
        }
      });
      attachObs.observe(document.body, { childList: true, subtree: true });
    } else if (hideAnchor) {
      attachHide(hideAnchor);
    }
    function attachHide(target) {
      if (!hasIO) return;
      var io2 = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          // Past the anchor (it left at the top) the dark footer comes: stay hidden there too.
          if (e.isIntersecting || e.boundingClientRect.top < 0) {
            aside.style.opacity = '0';
            aside.style.visibility = 'hidden';
            aside.style.pointerEvents = 'none';
          } else {
            aside.style.opacity = '';
            aside.style.visibility = '';
            aside.style.pointerEvents = '';
          }
        });
      }, { rootMargin: '0px 0px -40% 0px' });
      io2.observe(target);
    }

    // Older readers keep the same outline and footer behavior without IO.
    // One scheduled geometry read per frame keeps scrolling inexpensive.
    if (!hasIO) {
      const fallbackHeadings = Array.from(h2s);
      let scheduled = false;
      function updateOutline() {
        scheduled = false;
        const height = window.innerHeight;
        const visible = fallbackHeadings.find(function (heading) {
          const rect = heading.getBoundingClientRect();
          return rect.bottom > height * 0.3 && rect.top < height * 0.5;
        });
        if (visible) setActive(visible.id);
        const footer = document.querySelector('#dn-author-bio, footer.mag-footer, footer');
        const rect = footer && footer.getBoundingClientRect();
        const hidden = rect && rect.top < height * 0.6;
        aside.style.opacity = hidden ? '0' : '';
        aside.style.visibility = hidden ? 'hidden' : '';
        aside.style.pointerEvents = hidden ? 'none' : '';
      }
      function scheduleOutline() {
        if (scheduled) return;
        scheduled = true;
        if (typeof window.requestAnimationFrame === 'function') window.requestAnimationFrame(updateOutline);
        else setTimeout(updateOutline, 16);
      }
      window.addEventListener('scroll', scheduleOutline, { passive: true });
      window.addEventListener('resize', scheduleOutline, { passive: true });
      scheduleOutline();
    }

    // Hide on resize below threshold (matches initial TOC_MIN_WIDTH).
    // Also re-truncate text labels when crossing breakpoints.
    let lastWidth = window.innerWidth;
    window.addEventListener('resize', function () {
      const w = window.innerWidth;
      aside.style.display = (w >= TOC_MIN_WIDTH) ? '' : 'none';
      // Re-render labels if we crossed a break (1280 / 1400)
      const crossedBreak =
        (lastWidth < 1280 && w >= 1280) ||
        (lastWidth >= 1280 && w < 1280) ||
        (lastWidth < 1400 && w >= 1400) ||
        (lastWidth >= 1400 && w < 1400);
      if (crossedBreak) {
        aside.querySelectorAll('a[data-toc]').forEach(function (a) {
          const id = a.dataset.toc;
          const h = document.getElementById(id);
          if (!h) return;
          const txt = (h.textContent || '').trim();
          const maxChars = w >= 1400 ? 26 : (w >= 1280 ? 22 : 18);
          a.textContent = txt.length > maxChars ? txt.slice(0, maxChars - 1) + '…' : txt;
        });
      }
      lastWidth = w;
    });
  };


  // -----------------------------------------------------------------------
  // Font-size adjuster (S / M / L) — elder-friendly, persists in localStorage
  // Sits to the LEFT of existing back-to-top button (right:18px;bottom:24px)
  // -----------------------------------------------------------------------
  DN.addFontSizer = function () {
    if (document.getElementById('dn-font-sizer')) return;
    if (location.pathname.startsWith('/admin')) return;
    // Only show on article pages (where prose is heavy)
    if (!document.querySelector('.prose, #proseZh, .prose-zh')) return;

    // CODE_REVIEW Phase 6 — guard localStorage (storage-blocked browsers throw
    // on access); matches the scroll-position + A/B code in this bundle.
    var savedSize = 'M';
    try { savedSize = localStorage.getItem('dn-font-size') || 'M'; } catch (e) {}
    // H8 — added XL (大型字體模式) for elderly / low-vision users.
    var sizeMap = { 'S': '14px', 'M': '16px', 'L': '18px', 'XL': '22px' };
    if (!Object.prototype.hasOwnProperty.call(sizeMap, savedSize)) savedSize = 'M';
    var lineHeightMap = { 'S': '1.8', 'M': '1.85', 'L': '1.9', 'XL': '1.9' };
    // Reference lists are compact on screen (12px at M, assets/tw-mini.css);
    // scale them with the chosen size, never below 12px.
    var referenceSizeMap = { 'S': '12px', 'M': '12px', 'L': '14px', 'XL': '16px' };
    function applyFontSize(s) {
      var styleEl = document.getElementById('dn-font-size-style');
      // The default already ships in CSS before first paint. Re-injecting it
      // after the reading bundle loads needlessly lays out the entire article.
      if (s === 'M') {
        if (styleEl) styleEl.remove();
        try { localStorage.setItem('dn-font-size', s); } catch (e) {}
        return;
      }
      if (!styleEl) {
        styleEl = document.createElement('style');
        styleEl.id = 'dn-font-size-style';
        document.head.appendChild(styleEl);
      }
      var px = sizeMap[s] || sizeMap.M;
      var lh = lineHeightMap[s] || lineHeightMap.M;
      // Apply font size + matching line-height + larger headings for XL.
      styleEl.textContent =
        '.prose, .prose-zh, .prose-en, #proseZh, #proseEn, article.prose { font-size: ' + px + ' !important; line-height: ' + lh + ' !important; }' +
        '.prose p, .prose-zh p, .prose-en p, #proseZh p, #proseEn p, article.prose p, article.prose li, .prose-zh li, .prose-en li, #proseZh li, #proseEn li { font-size: ' + px + ' !important; line-height: ' + lh + ' !important; }' +
        (s === 'XL'
          ? 'article h2 { font-size: 1.55em !important; } article h3 { font-size: 1.28em !important; } article h4 { font-size: 1.12em !important; }'
          : '') +
        '@media screen { ol.references li, article ol.references li, .prose-zh ol.references li, .prose-en ol.references li, #proseZh ol.references li, #proseEn ol.references li, #references+ol li { font-size: ' + (referenceSizeMap[s] || referenceSizeMap.M) + ' !important; line-height: 1.5 !important; } }';
      try { localStorage.setItem('dn-font-size', s); } catch (e) {}
    }
    applyFontSize(savedSize);

    var wrap = document.createElement('div');
    wrap.id = 'dn-font-sizer';
    wrap.setAttribute('role', 'group');
    var english = document.documentElement.lang.startsWith('en');
    wrap.setAttribute('aria-label', english ? 'Text size' : '字型大小調整');
    // Sits at the bottom-right edge; back-to-top stacks above (bottom:182px).
    // Phones open it from the toolbar (DN.addSizeButton in blog-lang.js); its place
    // there comes from dn-below-fold.css.
    wrap.style.cssText =
      'position:fixed;right:18px;bottom:24px;z-index:49;display:flex;flex-direction:column;' +
      'background:#fff;border:1px solid var(--border, #e0dbd1);border-radius:22px;' +
      'overflow:hidden;opacity:0;' +
      'pointer-events:none;transition:opacity .25s;';

    ['S', 'M', 'L', 'XL'].forEach(function (s) {
      var b = document.createElement('button');
      b.type = 'button';
      b.dataset.size = s;
      b.style.cssText =
        'width:38px;height:32px;border:0;cursor:pointer;font-weight:700;' +
        'background:' + (s === savedSize ? 'var(--ac-fill)' : 'transparent') + ';' +
        'color:' + (s === savedSize ? 'var(--on-ac)' : 'var(--ac)') + ';';
      var labels = { 'S': { px: '12px', txt: '小' }, 'M': { px: '14px', txt: '中' }, 'L': { px: '16px', txt: '大' }, 'XL': { px: '18px', txt: '特大' } };
      b.style.fontSize = labels[s].px;
      b.setAttribute('data-zh', labels[s].txt);
      b.setAttribute('data-en', s);
      b.textContent = english ? s : labels[s].txt;
      b.setAttribute('aria-label', (english ? 'Text size ' : '字型大小 ') + s);
      b.setAttribute('aria-pressed', String(s === savedSize));
      b.title = '字型大小 ' + labels[s].txt + (s === 'XL' ? '(高齡友善)' : '');
      b.addEventListener('click', function () {
        applyFontSize(s);
        wrap.querySelectorAll('button[data-size]').forEach(function (x) {
          x.style.background = 'transparent';
          x.style.color = 'var(--ac)';
          x.setAttribute('aria-pressed', 'false');
        });
        b.style.background = 'var(--ac-fill)';
        b.style.color = 'var(--on-ac)';
        b.setAttribute('aria-pressed', 'true');
        if (typeof gtag === 'function') {
          try { gtag('event', 'font_size_change', { size: s, page_path: location.pathname }); } catch (e) {}
        }
      });
      wrap.appendChild(b);
    });
    var settings = document.getElementById('dn-reading-settings');
    if (settings) {
      wrap.style.position = 'static';
      wrap.style.flexDirection = 'row';
      wrap.style.flexWrap = 'wrap';
      wrap.style.opacity = '1';
      wrap.style.pointerEvents = 'auto';
      wrap.style.boxShadow = 'none';
      wrap.querySelectorAll('button').forEach(function (button) {
        button.style.width = '44px';
        button.style.height = '44px';
      });
      settings.appendChild(wrap);
      return;
    }
    // Below 1100px the control would cover the text, so it folds into one button
    // and opens sideways (styles: #dn-font-sizer.dn-fs-fold in dn-below-fold.css).
    var toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.id = 'dn-fs-toggle';
    var sizeWord = { ko: '글자 크기', ja: '文字サイズ' }[document.documentElement.lang] || (english ? 'Text size' : '調整字級');
    toggle.setAttribute('aria-label', sizeWord);
    toggle.setAttribute('aria-expanded', 'false');
    toggle.textContent = 'Aa';
    function fold(open) {
      wrap.classList.toggle('dn-fs-open', open);
      toggle.setAttribute('aria-expanded', String(open));
      var bar = document.querySelector('#dn-sticky-cta [data-cta="size"]');
      if (bar) bar.setAttribute('aria-expanded', String(open));
    }
    DN.foldFontSizer = fold;
    toggle.addEventListener('click', function () { fold(!wrap.classList.contains('dn-fs-open')); });
    document.addEventListener('click', function (e) { if (!wrap.contains(e.target)) fold(false); });
    wrap.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      fold(false);
      // Phones hide the toggle and open the control from the toolbar.
      var bar = document.querySelector('#dn-sticky-cta [data-cta="size"]');
      (bar && !toggle.getClientRects().length ? bar : toggle).focus();
    });
    wrap.classList.add('dn-fs-fold');
    wrap.appendChild(toggle);
    document.body.appendChild(wrap);
    if (DN.addSizeButton) DN.addSizeButton();

    // Show after scroll > 400 (similar trigger to back-to-top)
    var ticking = false;
    function update() {
      var scrolled = window.scrollY > 400;
      wrap.style.opacity = scrolled ? '1' : '0';
      wrap.style.pointerEvents = scrolled ? 'auto' : 'none';
      ticking = false;
    }
    window.addEventListener('scroll', function () {
      if (!ticking) { requestAnimationFrame(update); ticking = true; }
    }, { passive: true });
    // Font styles and controls were just inserted. Read restored scroll in the
    // next frame, alongside scroll updates, rather than forcing layout here.
    ticking = true;
    requestAnimationFrame(update);
  };

})();
