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
    '.dn-med-viewer{box-sizing:border-box;width:1000px;max-width:calc(100vw - 32px);max-height:calc(100vh - 32px);padding:16px;border:1px solid #e0dbd1;border-radius:8px;background:#fff;color:#262523}' +
    '.dn-med-viewer::backdrop{background:rgba(15,23,42,.65)}' +
    '.dn-med-viewer-header{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:12px}' +
    '.dn-med-viewer-header h2{margin:0;font-size:18px;line-height:1.5}' +
    '.dn-med-close{flex-shrink:0}' +
    '.dn-med-hint{display:none;margin:0 0 10px;font-size:14px;line-height:1.5;color:#6b675f}' +
    '.dn-med-viewer-scroll{overflow:auto;max-height:calc(100vh - 180px)}' +
    '.dn-med-viewer-scroll svg{display:block;width:960px;max-width:none;height:auto;cursor:zoom-out}' +
    '.dn-med-viewer-scroll.dn-whole svg{width:100%;max-height:calc(100vh - 180px);cursor:zoom-in}' +
    '@media (max-width:640px){.dn-med-hint{display:block}.dn-med-viewer{width:100vw;max-width:100vw;height:100vh;height:100dvh;max-height:none;margin:0;padding:12px;border:0;border-radius:0}.dn-med-viewer-header h2{font-size:16px}.dn-med-viewer-scroll{max-height:calc(100dvh - 122px)}}';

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
        // The drawing itself: a tall one stands narrower than its box in the window.
        function drawn(svg) {
          var box = svg.getBoundingClientRect(), view = svg.viewBox.baseVal;
          var width = view && view.height ? Math.min(box.width, box.height * view.width / view.height) : box.width;
          return { left: box.left + (box.width - width) / 2, top: box.top, width: width, height: box.height };
        }
        // Where the drawing is larger than the window: whole first, large around the point tapped.
        function zoom(event) {
          var box = viewport.getBoundingClientRect(), big = viewport.firstElementChild;
          if (!big) return;
          var was = drawn(big);
          if (viewport.classList.contains('dn-whole') && was.width >= 959) return;
          var x = ((event ? event.clientX : box.left + box.width / 2) - was.left) / was.width;
          var y = ((event ? event.clientY : box.top + box.height / 2) - was.top) / was.height;
          if (viewport.classList.toggle('dn-whole')) return;
          viewport.scrollLeft = x * viewport.scrollWidth - box.width / 2;
          viewport.scrollTop = y * viewport.scrollHeight - box.height / 2;
        }
        viewport.addEventListener('click', zoom);
        viewport.addEventListener('keydown', function (event) {
          if (event.key !== 'Enter' && event.key !== ' ') return;
          event.preventDefault();
          zoom();
        });
        var hint = document.createElement('p');
        hint.className = 'dn-med-hint';
        diagramLabel(hint, '點圖可放大或縮小', 'Tap the drawing to enlarge or shrink it');
        dialog.appendChild(header);
        dialog.appendChild(hint);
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
      // A width written on the drawing itself would keep it as small as the window.
      ['width', 'min-width', 'max-width', 'height'].forEach(function (name) { big.style.removeProperty(name); });
      viewport.appendChild(big);
      viewport.classList.add('dn-whole');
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
  function fitWords(svg, phone) {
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
        // In a phone layout cells are narrower, and a high rect is a zone of a chart, not a box of words.
        if (width < (phone ? 40 : 70) || (phone && r.Y - r.y > high * 6) || r.Y - r.y < high * (phone ? 1 : 1.3) || cx < r.x || cx > r.X || a.y < r.y - 2 || a.Y > r.Y + 2 || width >= best) return;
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

  // What a drawing is made of: every shape and line of words, with its place in viewBox units.
  function drawingLeaves(svg) {
    var frame = svg.viewBox.baseVal, matrix = svg.getScreenCTM && svg.getScreenCTM(), leaves = [];
    if (!matrix || !frame.width) return null;
    var back = matrix.inverse();
    Array.prototype.forEach.call(svg.querySelectorAll('*'), function (element, index) {
      if (!/^(rect|circle|ellipse|line|path|polygon|polyline|text|image|use)$/.test(element.tagName) ||
        element.closest('defs,marker,clipPath,mask,symbol,pattern')) return;
      var box = element.getBoundingClientRect();
      if (!box.width && !box.height) return;
      var leaf = { index: index, element: element, text: element.tagName === 'text',
        x: back.a * box.left + back.e, y: back.d * box.top + back.f,
        X: back.a * box.right + back.e, Y: back.d * box.bottom + back.f };
      // Where its own numbers begin; null for a turned or stretched element.
      var own = leaf.matrix = new DOMMatrix([back.a, back.b, back.c, back.d, back.e, back.f]).multiply(element.getScreenCTM());
      var moved = Math.abs(own.a - 1) < 0.01 && Math.abs(own.b) < 0.01;
      leaf.offX = moved ? own.e : null;
      leaf.offY = moved ? own.f : 0;
      if (leaf.text) leaf.size = parseFloat(getComputedStyle(element).fontSize) || 12;
      // The drawing's own background belongs to no part.
      leaf.back = leaf.X - leaf.x > frame.width * 0.94 && leaf.Y - leaf.y > frame.height * 0.9;
      leaves.push(leaf);
    });
    return leaves;
  }
  function cutStack(svg) {
    var title = svg.querySelector('title'), stack = document.createElement('div'), near = svg.closest('figure,.fig,.figure,.infographic');
    var caption = title || (near && near.querySelector('figcaption,.figcap,.infographic-title')) || svg.querySelector('text');
    stack.className = 'dn-cut';
    stack.setAttribute('role', 'img');
    stack.setAttribute('aria-label', title ? title.textContent : svg.getAttribute('aria-label') || (caption ? caption.textContent.trim() : ''));
    return stack;
  }
  function showCut(svg, stack, phone) {
    svg.classList.add('dn-cut-whole');
    svg.parentNode.insertBefore(stack, svg.nextSibling);
    // Letters are not equally wide at every size: fit the words again at the size they are shown in.
    Array.prototype.forEach.call(stack.querySelectorAll('svg'), function (part) { fitWords(part, phone); });
  }

  // Phones: a diagram of independent panels side by side is shown panel under panel, so that its
  // words can be read (10 units of a 680-unit drawing are 5px on a phone). data-cut on the <svg>
  // names the parts, chosen by eye: "top bottom x x; top bottom x", in viewBox units. Everything
  // above, between and below those parts keeps its own line. Tables, charts and flow charts
  // have data-phone instead (below).
  var CUT_TEXT = 13.5;  // px: the usual words of a drawing grow no larger than this
  function cutDiagram(svg) {
    var spec = svg.getAttribute('data-cut');
    if (!spec || !svg.getScreenCTM || svg.parentNode.querySelector('.dn-cut')) return;
    var bands = spec.split(';').map(function (part) { return part.trim().split(/\s+/).map(Number); });
    var frame = svg.viewBox.baseVal, leaves = drawingLeaves(svg), fits = true;
    if (!leaves) return;
    var sizes = leaves.filter(function (leaf) { return leaf.text; }).map(function (leaf) { return leaf.size; });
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
    var stack = cutStack(svg);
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
      if (part.panel) copy.classList.add('dn-cut-panel');
      stack.appendChild(cleanCopy(copy, part.view, scale));
    });
    showCut(svg, stack);
  }

  // Phones: data-phone sets the same drawing again in one column, from the drawing's own words and
  // shapes. Steps are divided by ";" and areas are "left top right bottom" in viewBox units:
  //   AREA         a box or lines of text (which wrap), or that piece of the drawing
  //   A | B        side by side;  A > B  the first leads to the second
  //   v [AREA]     an arrow down, with the words standing beside it
  //   A + B        one under the other inside one column
  //   =AREA        words shown a second time (a heading above each of its boxes)
  //   {AREA}       after ">", the words on that arrow
  //   box AREA     words in a frame that is no rectangle
  //   fit AREA L R      squeezed to the width of a phone, words unchanged; L R: the scale beside it
  //   chart AREA [F T] [- AREA]  bars or ranges with a scale (from F to T): names move above their rows
  // data-phone-left: every line of a box starts at the left (a table row with a right-hand column).
  // If one word of the drawing would be missing, the drawing stays as it is.
  var PHONE = 360;
  function phoneDiagram(svg) {
    var spec = svg.getAttribute('data-phone'), leaves = spec && drawingLeaves(svg);
    if (!leaves || svg.parentNode.querySelector('.dn-cut')) return;
    function take(area, again, not) {
      return leaves.filter(function (leaf) {
        if (leaf.back || (leaf.placed && !again)) return false;
        if (not && within(leaf, not)) return false;
        if (!within(leaf, area)) return false;
        leaf.shown = true;
        return (leaf.placed = true);
      });
    }
    function within(leaf, area) {
      var x = placeOf(leaf), y = (leaf.y + leaf.Y) / 2;
      return leaf.text ? x >= area[0] && x <= area[2] && y >= area[1] && y <= area[3]
        : leaf.x >= area[0] - 3 && leaf.X <= area[2] + 3 && leaf.y >= area[1] - 3 && leaf.Y <= area[3] + 3;
    }
    // The filled shape the words stand on, when it is larger than their box.
    function behind(inside) {
      var words = inside.filter(function (leaf) { return leaf.text; });
      return leaves.filter(function (leaf) {
        return !leaf.back && /^(ellipse|circle|rect)$/.test(leaf.element.tagName) && getComputedStyle(leaf.element).fill !== 'none' && words.every(function (word) {
          var x = placeOf(word), y = (word.y + word.Y) / 2;
          return leaf.index < word.index && x > leaf.x && x < leaf.X && y > leaf.y && y < leaf.Y;
        });
      }).pop();
    }
    function step(text) {
      text = text.trim();
      var kind = (/^(v|chart|fit|box)\b/.exec(text) || [])[0], parts = text.split(' - ');
      var numbers = (parts[0].match(/[\d.]+/g) || []).map(Number);
      if (kind === 'v') {
        var arrow = document.createElement('div');
        arrow.className = 'dn-cut-arrow';
        if (numbers.length) arrow.appendChild(wordsBlock(take(numbers)));
        return arrow;
      }
      if (kind === 'fit') return squeezed(svg, leaves, numbers);
      var not = (parts[1] || '').match(/[\d.]+/g);
      var inside = take(numbers, text.charAt(0) === '=', not && not.map(Number));
      if (!inside.length) return null;
      if (kind === 'chart') return phoneChart(svg, leaves, inside, numbers[4], numbers[5]);
      var frames = inside.filter(function (leaf) { return !leaf.text; });
      var solid = frames.filter(function (leaf) { return leaf.element.tagName !== 'line'; });
      if (inside.length > frames.length && (kind === 'box' || !frames.length || (solid.length === 1 && solid[0].element.tagName === 'rect' && inside.every(function (leaf) { return !leaf.text || (leaf.x > solid[0].x - 9 && (leaf.x + leaf.X) / 2 < solid[0].X); })))) return wordsBlock(inside, solid[0] || (kind === 'box' && behind(inside)));
      return pieceOf(svg, leaves, inside);
    }
    function column(text) {
      var steps = text.split(' + ').map(step);
      if (steps.indexOf(null) >= 0) return null;
      var cell = document.createElement('div'), area = (text.match(/[\d.]+/g) || []).map(Number);
      cell.className = 'dn-cut-cell';
      cell.style.flexGrow = area.length > 3 ? Math.max(60, area[2] - area[0]) : 100;
      steps.forEach(function (node) { cell.appendChild(node); });
      return cell;
    }
    var stack = cutStack(svg), complete = true;
    spec.split(';').forEach(function (line) {
      var leads = / > /.test(line), cells = line.split(leads ? ' > ' : ' | ');
      if (cells.length === 1 && line.indexOf(' + ') < 0) {
        var only = step(line);
        if (only) stack.appendChild(only); else complete = false;
        return;
      }
      var row = document.createElement('div');
      row.className = 'dn-cut-row';
      cells.forEach(function (text, i) {
        var on = /\{(.*)\}/.exec(text), cell = column(text.replace(/\{.*\}/, ''));
        if (!cell) { complete = false; return; }
        if (leads && i) {
          var arrow = document.createElement('div');
          arrow.className = 'dn-cut-arrow dn-cut-across';
          if (on) arrow.appendChild(wordsBlock(take(on[1].match(/[\d.]+/g).map(Number))));
          row.appendChild(arrow);
        }
        row.appendChild(cell);
      });
      stack.appendChild(row);
    });
    if (!complete || leaves.some(function (leaf) { return leaf.text && !leaf.placed; })) return;
    showCut(svg, stack, true);
    // A translation can be too long for the narrow layout: then the drawing is shown as it was made.
    if (!readable(stack)) { stack.remove(); svg.classList.remove('dn-cut-whole'); }
  }

  // Below 7px, or cut off, the whole drawing with its enlarge button serves the reader better.
  function readable(stack) {
    return Array.prototype.every.call(stack.querySelectorAll('svg text'), function (node) {
      var own = node.closest('svg'), b = own.getBoundingClientRect(), a = node.getBoundingClientRect();
      if (!b.width || !a.width) return true;
      return a.left > b.left - 1.5 && a.right < b.right + 1.5 && parseFloat(getComputedStyle(node).fontSize) * b.width / own.viewBox.baseVal.width >= 7;
    });
  }

  // Where words stand is where they are tied to: a translation is longer, the place is the same.
  function placeOf(leaf) {
    var anchor = leaf.text && leaf.offX !== null ? getComputedStyle(leaf.element).textAnchor : 'middle';
    return anchor === 'start' ? leaf.x + 4 : anchor === 'end' ? leaf.X - 4 : (leaf.x + leaf.X) / 2;
  }
  function attr(node, name) { return parseFloat(node.getAttribute(name)); }
  // Moves one shape or line of words of a copy: across() for x, down for y. Shapes keep their form
  // unless they are measured by the scale (bars, ranges, curves).
  function shift(leaf, node, across, down, gap) {
    var tag = node.tagName, wide = leaf.X - leaf.x, off = leaf.offX;
    if (off === null || tag === 'path' || tag === 'polygon' || tag === 'polyline' || tag === 'ellipse') {
      // Turned words and free forms: moved as a whole; free forms are as wide as the scale makes them.
      var from = across(leaf.x), k = leaf.text || wide < 14 ? 1 : (across(leaf.X) - from) / (wide || 1);
      if (k === 1) from = across((leaf.x + leaf.X) / 2) - wide / 2;
      var matrix = leaf.matrix;
      // In the element's own system: root = matrix * own; wanted = move * root.
      var own = matrix.inverse().multiply(new DOMMatrix([k, 0, 0, 1, from - leaf.x * k, down])).multiply(matrix);
      var before = node.getAttribute('transform');
      node.setAttribute('transform', 'matrix(' + [own.a, own.b, own.c, own.d, own.e, own.f].map(function (n) { return Math.round(n * 1000) / 1000; }).join(' ') + ')' );
      if (before) node.setAttribute('transform', before + ' ' + node.getAttribute('transform'));
      if (k !== 1) node.setAttribute('vector-effect', 'non-scaling-stroke');
      return;
    }
    ['y', 'y1', 'y2', 'cy'].forEach(function (name) { if (node.hasAttribute(name)) node.setAttribute(name, attr(node, name) + down); });
    if (tag === 'rect') {
      if (!node.hasAttribute('x')) node.setAttribute('x', 0);
      if (wide < 14 && !leaf.bar) node.setAttribute('x', across((leaf.x + leaf.X) / 2) - wide / 2 - off);
      else { node.setAttribute('x', across(leaf.x) - off); node.setAttribute('width', Math.max(1, across(leaf.X) - across(leaf.x))); }
      if (!node.hasAttribute('y') && down) node.setAttribute('y', down);
      return;
    }
    ['x', 'x1', 'x2', 'cx'].forEach(function (name) {
      if (!node.hasAttribute(name)) return;
      var x = across(attr(node, name) + off);
      if (leaf.text) {
        var anchor = getComputedStyle(leaf.element).textAnchor, left = anchor === 'middle' ? wide / 2 : anchor === 'end' ? wide : 0;
        if (!left && gap) x += gap;
        x = Math.max(left + 1, Math.min(PHONE - 1 - (wide - left), x));
      }
      node.setAttribute(name, x - off);
    });
  }
  // The widest scale at which every word still ends inside the drawing.
  function widest(words, from, left, limit, gap) {
    return words.reduce(function (scale, leaf) {
      var anchor = getComputedStyle(leaf.element).textAnchor, wide = leaf.X - leaf.x;
      var at = anchor === 'middle' ? (leaf.x + leaf.X) / 2 : anchor === 'end' ? leaf.X : leaf.x;
      var after = anchor === 'middle' ? wide / 2 : anchor === 'end' ? 0 : wide + (gap || 0);
      return at - from > 20 ? Math.min(scale, (PHONE - 2 - after - left) / (at - from)) : scale;
    }, limit);
  }

  function squeezed(svg, leaves, area) {
    var from = area[0], to = area[2], top = area[1], bottom = area[3], scaleLeft = area[4], beside = scaleLeft === undefined ? 0 : area[5] - scaleLeft;
    var kept = [], words = [];
    leaves.forEach(function (leaf) {
      if (leaf.back || (leaf.shown && !leaf.text)) return;
      var x = placeOf(leaf), y = (leaf.y + leaf.Y) / 2, line = leaf.element.tagName === 'line', straight = line && (leaf.X - leaf.x < 2 || leaf.Y - leaf.y < 2);
      var side = beside && x >= scaleLeft && x <= area[5];
      if (leaf.text) {
        if (y < top || y > bottom || (!side && (leaf.placed || x < from - 2 || x > to + 2))) return;
        leaf.placed = true;
        if (!side) words.push(leaf);
      } else if (straight || leaf.element.tagName === 'rect') {
        // Grid lines and layers go on beyond the part shown here: cut at its edge.
        if (!side && (leaf.X < from - 1 || leaf.x > to + 1)) return;
        if (leaf.Y < top - 1 || leaf.y > bottom + 1) return;
        if (!line && !side && (leaf.y < top - 3 || leaf.Y > bottom + 3)) return;
      } else if (y < top || y > bottom || (!side && (leaf.x < from - 3 || leaf.X > to + 3))) return;
      kept.push({ leaf: leaf, side: side });
    });
    if (!words.length && kept.length < 2) return null;
    var left = beside ? beside + 2 : 2, scale = widest(words, from, left, Math.min(1, (PHONE - left - 2) / (to - from)), 8);
    var copy = cloneDiagram(svg), nodes = Array.prototype.slice.call(copy.querySelectorAll('*'));
    var across = function (x) { return left + (Math.max(from, Math.min(to, x)) - from) * scale; };
    kept.forEach(function (item) {
      var leaf = item.leaf, node = nodes[leaf.index];
      if (item.side) shift(leaf, node, function (x) { return x > area[5] ? across(x) : x - scaleLeft + 1; }, 0);
      else shift(leaf, node, leaf.x < from && beside && !leaf.text ? function (x) { return x < from ? Math.max(1, Math.min(left, x - scaleLeft + 1)) : across(x); } : across, 0, 8 * (1 - scale));
      if (leaf.element.tagName === 'line' && leaf.X - leaf.x < 2) {
        // An upright line that goes on above or below.
        var y1 = attr(node, 'y1'), y2 = attr(node, 'y2'), offY = leaf.offY || 0;
        node.setAttribute('y1', Math.max(top, Math.min(bottom, y1 + offY)) - offY);
        node.setAttribute('y2', Math.max(top, Math.min(bottom, y2 + offY)) - offY);
      }
    });
    keepOnly(nodes, leaves, kept.map(function (item) { return item.leaf; }));
    var high = Math.max(top, Math.min.apply(null, kept.map(function (item) { return item.leaf.y; }))) - 5;
    var low = Math.min(bottom, Math.max.apply(null, kept.map(function (item) { return item.leaf.Y; }))) + 6;
    var right = words.reduce(function (most, leaf) {
      var anchor = getComputedStyle(leaf.element).textAnchor, wide = leaf.X - leaf.x;
      return Math.max(most, anchor === 'middle' ? across((leaf.x + leaf.X) / 2) + wide / 2 : anchor === 'end' ? across(leaf.X) : across(leaf.x) + wide + 8 * (1 - scale));
    }, across(to));
    return cleanCopy(copy, [0, high, Math.min(PHONE, right + 3), low - high]);
  }

  function phoneChart(svg, leaves, inside, from, to) {
    var given = from !== undefined;
    var mid = function (leaf) { return (leaf.y + leaf.Y) / 2; }, at = function (leaf) { return (leaf.x + leaf.X) / 2; }, wide = function (leaf) { return leaf.X - leaf.x; };
    var upright = inside.filter(function (leaf) { return leaf.element.tagName === 'line' && wide(leaf) < 2 && leaf.Y - leaf.y > 30; });
    if (!upright.length) return null;
    if (!given) { from = Math.min.apply(null, upright.map(at)); to = Math.max.apply(null, upright.map(at)); }
    var top = Math.min.apply(null, upright.map(function (leaf) { return leaf.y; })), bottom = Math.max.apply(null, upright.map(function (leaf) { return leaf.Y; }));
    var rest = inside.filter(function (leaf) { return upright.indexOf(leaf) < 0; });
    var key = rest.filter(function (leaf) { return mid(leaf) < top; }), below = rest.filter(function (leaf) { return mid(leaf) > bottom - (given ? 8 : 0); });
    var body = rest.filter(function (leaf) { return key.indexOf(leaf) < 0 && below.indexOf(leaf) < 0; });
    var middle = function (leaf) { return getComputedStyle(leaf.element).textAnchor === 'middle'; };
    var notes = below.filter(function (leaf) { return leaf.text && !middle(leaf); });
    var names = body.filter(function (leaf) { return leaf.text && (given ? leaf.x < from - 20 && leaf.X < (middle(leaf) ? from + 40 : (from + to) / 2) : leaf.X <= from + 2); }).sort(function (a, b) { return a.y - b.y; });
    if (!names.length) return null;
    // A name and the smaller line under it belong together.
    var blocks = [];
    names.forEach(function (name) {
      var last = blocks[blocks.length - 1];
      if (last && name.y - last[last.length - 1].y < 24) last.push(name); else blocks.push([name]);
    });
    var marks = body.filter(function (leaf) { return names.indexOf(leaf) < 0; });
    // Every bar is marked, short ones too: they start at the axis and are as long as the scale makes them.
    marks.forEach(function (leaf) { leaf.bar = leaf.element.tagName === 'rect' && Math.abs(leaf.x - from) < 3; });
    var bars = marks.some(function (leaf) { return leaf.bar; });
    var ends = bars ? [] : marks.filter(function (leaf) { return leaf.text && leaf.x > to - 2 && (!given || leaf.x > to); });
    var first = below.filter(function (leaf) { return leaf.text && Math.abs(at(leaf) - from) < 5; })[0];
    var left = Math.max(5, first ? wide(first) / 2 + 1 : 0);
    var spread = marks.concat(below).filter(function (leaf) { return leaf.text && ends.indexOf(leaf) < 0 && notes.indexOf(leaf) < 0 && !(middle(leaf) && wide(leaf) > 60); });
    var scale = widest(spread, from, left, (PHONE - 4 - left) / (Math.max.apply(null, [to].concat(marks.filter(function (leaf) { return !leaf.text; }).map(function (leaf) { return leaf.X; }))) - from));
    var across = function (x) { return left + (x - from) * scale; };
    var copy = cloneDiagram(svg), nodes = Array.prototype.slice.call(copy.querySelectorAll('*'));
    var node = function (leaf) { return nodes[leaf.index]; };
    var grown = 0, fits = true;
    if (given) key.forEach(function (leaf) { shift(leaf, node(leaf), across, 0); });
    else {
      // The key: one sign and its words after the other, on a new line where the line is full.
      var x = left;
      key.filter(function (leaf) { return leaf.text; }).sort(function (a, b) { return a.x - b.x; }).forEach(function (word) {
        var sign = key.filter(function (leaf) { return !leaf.text && leaf.X <= word.x + 1 && word.x - leaf.X < 14; })[0];
        var start = sign ? sign.x : word.x;
        if (x > left && x + word.X - start > PHONE - 2) { x = left; grown += 18; }
        [word, sign].forEach(function (leaf) { if (leaf) node(leaf).setAttribute('transform', 'translate(' + (x - start) + ' ' + grown + ')'); });
        x += word.X - start + 16;
      });
    }
    var keyRows = grown, center = function (block) { return (block[0].y + block[block.length - 1].Y) / 2; }, lowest = top;
    blocks.forEach(function (block, i) {
      var next = blocks[i + 1];
      var row = marks.filter(function (leaf) {
        if (given) return (i === 0 || mid(leaf) >= block[0].y - 5) && (!next || mid(leaf) < next[0].y - 5);
        return blocks.every(function (other) { return Math.abs(center(other) - mid(leaf)) >= Math.abs(center(block) - mid(leaf)); });
      });
      var plain = row.filter(function (leaf) { return ends.indexOf(leaf) < 0; });
      if (!plain.length) { fits = false; return; }
      var head = Math.min.apply(null, plain.map(function (leaf) { return leaf.y; }));
      var line = given ? block[0].y + grown : head + grown + 4, last = 0;
      block.forEach(function (name) {
        var y = line + (name.y - block[0].y);
        node(name).setAttribute('x', 3 - (name.offX || 0));
        node(name).setAttribute('y', attr(node(name), 'y') + y - name.y);
        node(name).setAttribute('text-anchor', 'start');
        node(name).style.cssText += ';paint-order:stroke;stroke:#fff;stroke-width:4px';
        last = y + name.Y - name.y;
      });
      row.filter(function (leaf) { return ends.indexOf(leaf) >= 0; }).forEach(function (leaf) {
        node(leaf).setAttribute('x', PHONE - 3 - (leaf.offX || 0));
        node(leaf).setAttribute('y', attr(node(leaf), 'y') + line - leaf.y);
        node(leaf).setAttribute('text-anchor', 'end');
        if (wide(leaf) + wide(block[0]) > PHONE - 16) fits = false;
      });
      if (block.some(function (name) { return wide(name) > PHONE - 6; })) fits = false;
      grown = Math.max(grown, last + 5 - head);
      if (!bars) plain.forEach(function (leaf) { if (leaf.text) node(leaf).style.cssText += ';paint-order:stroke;stroke:#fff;stroke-width:4px'; });
      plain.forEach(function (leaf) { shift(leaf, node(leaf), across, grown); lowest = Math.max(lowest, leaf.Y); });
    });
    if (!fits) return null;
    // Nothing between the last row and the scale (another box stood there): no empty room.
    var room = Math.max(0, bottom - lowest - 12), foot = grown - room;
    upright.forEach(function (leaf) {
      var line = node(leaf), offY = leaf.offY || 0;
      ['x1', 'x2'].forEach(function (name) { line.setAttribute(name, across(attr(line, name) + leaf.offX) - leaf.offX); });
      var up = attr(line, 'y1') < attr(line, 'y2') ? 'y1' : 'y2';
      line.setAttribute(up, leaf.y - offY + keyRows);
      line.setAttribute(up === 'y1' ? 'y2' : 'y1', leaf.Y - offY + foot);
    });
    below.forEach(function (leaf) { if (notes.indexOf(leaf) < 0) shift(leaf, node(leaf), across, foot); });
    keepOnly(nodes, leaves, inside.filter(function (leaf) { return notes.indexOf(leaf) < 0; }));
    var high = Math.min.apply(null, key.concat(upright).map(function (leaf) { return leaf.y; })) - 4;
    cleanCopy(copy, [0, high, PHONE, Math.max.apply(null, below.filter(function (leaf) { return notes.indexOf(leaf) < 0; }).concat(upright).map(function (leaf) { return leaf.Y; })) + foot + 5 - high]);
    if (!notes.length) return copy;
    var both = document.createElement('div');
    both.appendChild(copy);
    both.appendChild(wordsBlock(notes));
    return both;
  }

  function keepOnly(nodes, leaves, kept) {
    leaves.forEach(function (leaf) { if (kept.indexOf(leaf) < 0) nodes[leaf.index].remove(); });
  }
  function cleanCopy(copy, view, scale) {
    Array.prototype.forEach.call(copy.querySelectorAll('title,desc'), function (node) { node.remove(); });
    ['role', 'aria-labelledby', 'aria-label', 'data-cut', 'data-phone', 'data-fitted', 'width', 'height', 'id'].forEach(function (name) { copy.removeAttribute(name); });
    copy.setAttribute('aria-hidden', 'true');
    copy.setAttribute('viewBox', view.map(function (n) { return Math.round(n * 10) / 10; }).join(' '));
    copy.style.maxWidth = Math.round(view[2] * (scale || 1.12)) + 'px';
    return copy;
  }
  function pieceOf(svg, leaves, inside) {
    var copy = cloneDiagram(svg), sizes = inside.filter(function (leaf) { return leaf.text; }).map(function (leaf) { return leaf.size; }).sort(function (a, b) { return a - b; });
    keepOnly(Array.prototype.slice.call(copy.querySelectorAll('*')), leaves, inside);
    var edge = inside.reduce(function (b, leaf) { return [Math.min(b[0], leaf.x), Math.min(b[1], leaf.y), Math.max(b[2], leaf.X), Math.max(b[3], leaf.Y)]; }, [Infinity, Infinity, -Infinity, -Infinity]);
    var high = edge[3] - edge[1] + 12;
    return cleanCopy(copy, [edge[0] - 6, edge[1] - 6, edge[2] - edge[0] + 12, high], sizes.length ? CUT_TEXT / sizes[sizes.length >> 1] : Math.min(1.12, 330 / high));
  }
  // The colour of a frame; of a shaded one, the shade its words are read on best.
  function plainColour(svg, paint, words) {
    var shade = /url\(["']?#([^"')]+)/.exec(paint);
    if (!shade) return paint;
    var light = function (colour) { var c = colour.match(/[\d.]+/g) || [0, 0, 0]; return c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11; };
    return Array.prototype.map.call(svg.querySelectorAll('[id="' + shade[1] + '"] stop'), function (stop) { return getComputedStyle(stop).stopColor; })
      .sort(function (a, b) { return Math.abs(light(b) - light(words)) - Math.abs(light(a) - light(words)); })[0] || 'transparent';
  }
  function wordsBlock(inside, frame) {
    var note = document.createElement('div'), words = inside.filter(function (leaf) { return leaf.text; });
    // As drawn, before a long line was set smaller.
    var drawn = function (leaf) { return attr(leaf.element, 'font-size') || leaf.size; };
    var usual = words.map(drawn).sort(function (a, b) { return a - b; })[words.length >> 1] || 12;
    note.className = 'dn-cut-note';
    words.sort(function (a, b) { return Math.abs(a.y - b.y) > 3 ? a.y - b.y : a.x - b.x; }).forEach(function (leaf) {
      var line = document.createElement('div'), look = getComputedStyle(leaf.element);
      line.textContent = leaf.element.textContent;
      if (!line.textContent.trim()) return;
      line.style.color = look.fill;
      line.style.fontWeight = look.fontWeight;
      if (drawn(leaf) > usual * 1.4) line.style.fontSize = '22px';
      if (words.length > 1 && (look.textAnchor === 'start' || (frame && leaf.element.ownerSVGElement.hasAttribute('data-phone-left')))) line.style.textAlign = 'left';
      note.appendChild(line);
    });
    if (frame) {
      var skin = getComputedStyle(frame.element), root = frame.element.ownerSVGElement;
      note.classList.add('dn-cut-box');
      if (skin.fill !== 'none') note.style.backgroundColor = plainColour(root, skin.fill, getComputedStyle(words[0].element).fill);
      if (skin.stroke !== 'none') note.style.borderColor = plainColour(root, skin.stroke, 'rgb(255,255,255)');
      if (skin.strokeDasharray !== 'none') note.style.borderStyle = 'dashed';
    }
    return note;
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
      '.dn-cut-box{padding:10px 12px;border:1.5px solid transparent;border-radius:8px}' +
      '.dn-cut-row{display:flex;gap:8px;margin:0 0 12px;align-items:stretch}.dn-cut-cell{flex:1 1 0;min-width:0;display:flex;flex-direction:column}' +
      '.dn-cut-row .dn-cut-note{margin:0;padding:0 2px;font-size:13px}.dn-cut-row .dn-cut-box{padding:9px 5px;flex:0 0 auto}.dn-cut-row .dn-cut-cell>:last-child:not(svg):not(.dn-cut-arrow){flex:1 0 auto}' +
      '.dn-cut-row svg{margin:0 auto!important}.dn-cut-note{overflow-wrap:anywhere}' +
      '.dn-cut-box{display:flex;flex-direction:column;justify-content:center}' +
      '.dn-cut-arrow{position:relative;min-height:30px;margin:-8px 0 4px;display:flex;align-items:center;justify-content:center;flex:1 0 auto;color:#5e574e}' +
      '.dn-cut-row .dn-cut-arrow{margin:4px 0}' +
      '.dn-cut-arrow:before{content:"";position:absolute;left:50%;top:2px;bottom:7px;border-left:1.6px solid}' +
      '.dn-cut-arrow:after{content:"";position:absolute;left:50%;bottom:1px;margin-left:-4.2px;border:5px solid transparent;border-top:8px solid;border-bottom:0}' +
      '.dn-cut-arrow>.dn-cut-note{margin:0 0 0 50%!important;padding:2px 0 8px 10px!important;text-align:left;font-size:13px;width:50%}' +
      '.dn-cut-across{flex:0 0 22px;min-height:0;margin:0!important}.dn-cut-across:before{left:0;right:7px;top:50%;bottom:auto;border:0;border-top:1.6px solid}' +
      '.dn-cut-across:after{left:auto;right:0;top:50%;bottom:auto;margin:-4.2px 0 0;border:5px solid transparent;border-left:8px solid;border-right:0}' +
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

  // Older Safari does not lay out what a closed fold holds: such a drawing waits until it is opened.
  function whenShown(svg, run) {
    var fold = svg.closest('details:not([open])');
    if (!fold || svg.getBoundingClientRect().width) return run();
    fold.addEventListener('toggle', function () { whenShown(svg, run); }, { once: true });
  }

  // Measured only where it is used: a tablet turned to a narrow window cuts it then.
  function cutOnPhones(svg) {
    if (!window.matchMedia) return;
    var phone = window.matchMedia('(max-width: 640px)');
    var cut = function () {
      if (phone.matches) whenShown(svg, function () { keepPlace(function () { (svg.hasAttribute('data-phone') ? phoneDiagram : cutDiagram)(svg); }); });
    };
    cut();
    if (phone.addEventListener) phone.addEventListener('change', cut);
  }

  // An older drawing that says how it stands on a phone. Other languages translate its words as
  // soon as it is added, so it is cut after that.
  function cutAdded(figure) {
    var svg = figure.querySelector('svg[data-phone]');
    if (!svg) return;
    diagramCss();
    setTimeout(function () { cutOnPhones(svg); }, 0);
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
        whenShown(svg, function () {
          fitWords(svg);
          cutOnPhones(svg);
        });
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
          s.src = '/blog/blog-diagrams.min.js?v=202701021200';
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
        '.dn-med-fig{margin:28px 0;background:#fff;border:1px solid var(--border,#e0dbd1);border-radius:8px;padding:18px;box-shadow:0 4px 14px -8px rgba(15,23,42,.12);min-height:120px;display:flex;flex-direction:column;justify-content:center}' +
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
          cutAdded(fig);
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
      if (anchor.parentNode.tagName === 'SUMMARY') anchor = anchor.parentNode;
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
          cutAdded(fig);
        }
      }
    });
  };


  // -----------------------------------------------------------------------
  // Long articles: the part for professionals and the list of references start folded (approved
  // 2026-12-30). The HTML itself stays open, so a page without this script, a search engine and
  // the printer get all of it.
  // -----------------------------------------------------------------------
  function unfold(target) {
    var fold = target && target.closest && target.closest('details.dn-fold');
    if (fold && !fold.open) fold.open = true;
  }

  // Older addresses of a heading stand right before it and belong to it, not to the part above.
  var ANCHOR = '.dn-legacy-anchor,.dn-locale-anchor';

  function foldSection(h2, note) {
    if (!h2 || h2.closest('details')) return;
    var fold = document.createElement('details'), row = document.createElement('summary');
    fold.className = 'dn-fold';
    // A reader who is already there (a link into it, the back button) finds it open.
    var target = null;
    try { target = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1))); } catch (e) { /* not an id */ }
    var part = [], next = h2.nextElementSibling;
    while (next && next.tagName !== 'H2') { part.push(next); next = next.nextElementSibling; }
    while (next && part.length && part[part.length - 1].matches(ANCHOR)) part.pop();
    if (!part.length) return;
    var anchors = [];
    for (var above = h2.previousElementSibling; above && above.matches(ANCHOR); above = above.previousElementSibling) anchors.push(above);
    fold.open = (window.pageYOffset > 0 && h2.getBoundingClientRect().top < window.innerHeight) ||
      !!target && (target === h2 || anchors.indexOf(target) >= 0 || part.some(function (node) { return node.contains(target); }));
    h2.parentNode.insertBefore(fold, h2);
    row.appendChild(h2);
    anchors.forEach(function (anchor) { row.appendChild(anchor); });
    if (note) {
      var hint = document.createElement('span');
      hint.className = 'dn-fold-note';
      hint.textContent = note;
      row.appendChild(hint);
    }
    fold.appendChild(row);
    part.forEach(function (node) { fold.appendChild(node); });
  }

  DN.foldArticle = function () {
    var prose = outlineProse();
    if (!prose || prose.querySelector('details.dn-fold')) return;
    prose.querySelectorAll('h2').forEach(function (h2) {
      var after = h2.nextElementSibling;
      if (!h2.classList.contains('dn-pro-h2') && !(after && after.classList.contains('advanced'))) return;
      var topics = [];
      for (; after && after.tagName !== 'H2'; after = after.nextElementSibling) {
        (after.tagName === 'H3' ? [after] : Array.from(after.querySelectorAll('h3'))).forEach(function (h3) { topics.push(h3.textContent.trim()); });
      }
      foldSection(h2, topics.slice(0, 4).join('　'));
    });
    prose.querySelectorAll('ol.references').forEach(function (list) {
      var h2 = list.previousElementSibling;
      while (h2 && h2.tagName !== 'H2') h2 = h2.previousElementSibling;
      // Only a section that is the list itself, not a list at the end of another section.
      for (var between = h2 && h2.nextElementSibling; between && between !== list && between.tagName === 'P';) between = between.nextElementSibling;
      if (between === list) foldSection(h2, String(list.children.length));
    });
    // 計算 …: the calculator of this page once it is there; before that, or without scripts, the one in /tools.
    prose.addEventListener('click', function (event) {
      var jump = event.target.closest('a[data-calc]');
      var tool = jump && document.getElementById(jump.getAttribute('data-calc'));
      if (!tool || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      if (DN.layoutNow) DN.layoutNow();
      history.pushState(history.state, '', '#' + tool.id);
      tool.scrollIntoView();
    });
    document.addEventListener('click', function (event) {
      var link = event.target.closest && event.target.closest('a[href^="#"]');
      if (!link || link.classList.contains('dn-cite-a')) return;
      try { unfold(document.getElementById(decodeURIComponent(link.getAttribute('href').slice(1)))); } catch (e) { /* not an id */ }
    }, true);
    window.addEventListener('hashchange', function () {
      try { unfold(document.getElementById(decodeURIComponent(location.hash.slice(1)))); } catch (e) { /* not an id */ }
    });
    var closed = [];
    window.addEventListener('beforeprint', function () {
      closed = Array.from(prose.querySelectorAll('details.dn-fold:not([open])'));
      closed.forEach(function (fold) { fold.open = true; });
    });
    window.addEventListener('afterprint', function () { closed.forEach(function (fold) { fold.open = false; }); });
  };

  // A citation number opens its sources beside the sentence, so the reader keeps the place.
  DN.linkCitations = function () {
    var prose = outlineProse();
    var list = prose && prose.querySelector('ol.references');
    if (!list) return;
    var marks = prose.querySelectorAll('sup.dn-cite'), card = null, from = null;
    if (!marks.length) return;
    function numbers(text) {
      var found = [];
      (text.match(/\d+(?:[-\u2013]\d+)?/g) || []).forEach(function (part) {
        var ends = part.split(/[-\u2013]/).map(Number);
        for (var n = ends[0]; n <= (ends[1] || ends[0]) && found.length < 40; n++) if (list.children[n - 1]) found.push(n);
      });
      return found;
    }
    marks.forEach(function (mark) {
      if (mark.closest('a') || !numbers(mark.textContent).length) return;
      var link = document.createElement('a');
      link.className = 'dn-cite-a';
      link.href = '#refs';
      link.setAttribute('aria-haspopup', 'dialog');
      while (mark.firstChild) link.appendChild(mark.firstChild);
      mark.appendChild(link);
    });
    function hide(focus) {
      if (!card || card.hidden) return;
      card.hidden = true;
      if (from) from.classList.remove('on');
      if (focus && from) from.focus({ preventScroll: true });
      from = null;
    }
    function show(link) {
      if (!card) {
        card = document.createElement('div');
        card.id = 'dn-cite-card';
        card.setAttribute('role', 'dialog');
        card.tabIndex = -1;
        card.innerHTML = '<div class="dn-cite-head"><a href="#refs" data-dn-text-only></a><button type="button"></button></div><ol></ol>';
        diagramLabel(card.querySelector('a'), '參考資料', 'References');
        diagramLabel(card.querySelector('button'), '關閉', 'Close');
        card.setAttribute('aria-label', card.querySelector('a').textContent);
        card.querySelector('button').addEventListener('click', function () { hide(true); });
        card.querySelector('a').addEventListener('click', function (event) {
          event.preventDefault();
          var first = list.children[card.querySelector('li').value - 1];
          hide(false);
          unfold(list);
          first.scrollIntoView({ block: 'center' });
        });
        document.addEventListener('keydown', function (event) { if (event.key === 'Escape') hide(true); });
        document.addEventListener('pointerdown', function (event) {
          if (!card.contains(event.target) && !event.target.closest('.dn-cite-a')) hide(false);
        });
        document.body.appendChild(card);
      }
      var entries = card.querySelector('ol');
      entries.textContent = '';
      numbers(link.textContent).forEach(function (n) {
        var item = document.createElement('li');
        item.value = n;
        item.innerHTML = list.children[n - 1].innerHTML;
        entries.appendChild(item);
      });
      hide(false);
      from = link;
      link.classList.add('on');
      card.hidden = false;
      card.style.left = card.style.top = '';
      if (window.innerWidth > 767) {
        var at = link.getBoundingClientRect(), box = card.getBoundingClientRect();
        var under = at.bottom + 10 + box.height < window.innerHeight;
        card.style.left = Math.max(16, Math.min(at.left - 40, window.innerWidth - box.width - 16)) + 'px';
        card.style.top = Math.max(76, under ? at.bottom + 10 : at.top - box.height - 10) + 'px';
      }
      card.focus({ preventScroll: true });
    }
    prose.addEventListener('click', function (event) {
      var link = event.target.closest('.dn-cite-a');
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      if (from === link) hide(true); else show(link);
    });
    var y = 0;
    window.addEventListener('scroll', function () {
      if (!from) { y = window.pageYOffset; return; }
      if (window.innerWidth > 767 && Math.abs(window.pageYOffset - y) > 160) hide(false);
    }, { passive: true });
  };

  // A table of sentences leaves a phone four characters to a line: there each row becomes a block
  // that names every column. Short values stay a table that scrolls sideways.
  DN.stackTables = function () {
    var prose = outlineProse();
    if (!prose || !window.matchMedia) return;
    var phone = window.matchMedia('(max-width:640px)');
    var done = false;
    function weight(text) {
      var wide = (text.match(/[\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]/g) || []).length;
      return wide + (text.length - wide) / 2;
    }
    // A table that stays a table: give a column of words room for five characters a line, so the
    // table slides sideways instead of standing its words on end. Numbers need no extra room.
    function fitColumns(table) {
      var need = [], rows = Array.from(table.rows), first = rows[0];
      if (!first || first.cells.length < 3 || first.querySelector('[colspan]')) return;
      rows.forEach(function (row) {
        if (row.cells.length !== first.cells.length) return;
        Array.from(row.cells).forEach(function (cell, i) {
          var room = Math.min(weight(cell.textContent.trim()), row === first ? 3 : 5);
          need[i] = Math.max(need[i] || 0, room);
        });
      });
      Array.from(first.cells).forEach(function (cell, i) {
        var box = getComputedStyle(cell);
        cell.style.minWidth = 'calc(' + need[i] + 'em + ' + (parseFloat(box.paddingLeft) + parseFloat(box.paddingRight)) + 'px)';
      });
    }
    function run() {
      if (done || !phone.matches) return;
      done = true;
      prose.querySelectorAll('.dn-table-scroll>table.dn').forEach(function (table) {
        if (!stack(table)) fitColumns(table);
      });
    }
    function stack(table) {
      var head = table.tHead && table.tHead.rows.length === 1 && table.tHead.rows[0];
      if (!head || head.cells.length < 3 || table.tHead.querySelector('[colspan]') || table.querySelector('[rowspan]') || table.tFoot) return false;
      var rows = Array.from(table.tBodies).reduce(function (all, body) { return all.concat(Array.from(body.rows)); }, []);
      // A row that is one cell across the table names the group under it.
      rows = rows.filter(function (row) {
        var group = row.cells.length < head.cells.length && Array.from(row.cells).every(function (cell, i) { return !i || !cell.textContent.trim(); });
        if (group) row.classList.add('dn-group');
        return !group;
      });
      var total = 0, cells = 0, longest = 0;
      if (!rows.length || rows.some(function (row) { return row.cells.length !== head.cells.length; })) return false;
      rows.forEach(function (row) {
        for (var i = 1; i < row.cells.length; i++) {
          var size = weight(row.cells[i].textContent.trim());
          total += size; cells++; longest = Math.max(longest, size);
        }
      });
      // Room for one line of a column, in characters, on a 390px phone.
      if (total / cells < 48 / head.cells.length && longest < 40) return false;
      table.classList.add('dn-stack');
      table.setAttribute('role', 'table');
      head.parentNode.setAttribute('role', 'rowgroup');
      head.setAttribute('role', 'row');
      Array.from(head.cells).forEach(function (cell) { cell.setAttribute('role', 'columnheader'); });
      Array.from(table.tBodies).forEach(function (body) { body.setAttribute('role', 'rowgroup'); });
      rows.forEach(function (row) {
        row.setAttribute('role', 'row');
        Array.from(row.cells).forEach(function (cell, i) {
          cell.setAttribute('role', i || cell.tagName === 'TD' ? 'cell' : 'rowheader');
          if (i) cell.setAttribute('data-label', head.cells[i].textContent.trim());
        });
      });
      return true;
    }
    run();
    if (phone.addEventListener) phone.addEventListener('change', run);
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
    details.style.cssText = 'margin:18px 0 24px;background:#eef1f4;border:1px solid #b9cbdb;border-radius:8px;padding:0;overflow:hidden';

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
        '<span style="position:absolute;left:0;top:5px;width:24px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;color:#46607a;background:#fff;border:1px solid #b9cbdb;border-radius:8px">' + (i + 1) + '</span>' +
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
        'background:#fff;border:1px solid #b9cbdb;border-radius:8px;' +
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
        unfold(proseEl.querySelectorAll('h2[id]')[data.h2i]);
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
        // Keep the marked entry inside the outline's own window.
        if (active && !l.hasAttribute('aria-current')) {
          const top = l.offsetTop, room = aside.clientHeight;
          if (top < aside.scrollTop + 24 || top + l.offsetHeight > aside.scrollTop + room - 24) aside.scrollTop = top - room / 3;
        }
        l.style.color = active ? 'var(--ac)' : 'var(--muted)';
        l.style.fontWeight = active ? '700' : '';
        if (active) l.setAttribute('aria-current', 'true'); else l.removeAttribute('aria-current');
      });
    }
    const hasIO = typeof window.IntersectionObserver === 'function';
    if (hasIO) {
      // Everything above the upper quarter of the window counts as passed, so a jump over
      // several sections is noticed too, whichever way it goes.
      const passed = new Set();
      const io = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) { passed[e.isIntersecting ? 'add' : 'delete'](e.target); });
        const now = Array.from(h2s).filter(function (h) { return passed.has(h); }).pop();
        setActive(now ? now.id : '');
      }, { rootMargin: '1000000px 0px -75% 0px' });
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
      }, { rootMargin: target.tagName === 'FOOTER' ? '0px' : '0px 0px -40% 0px' });  // no overlap with the dark footer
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
        const passed = fallbackHeadings.filter(function (heading) {
          return heading.getClientRects().length && heading.getBoundingClientRect().top < height * 0.25;
        }).pop();
        setActive(passed ? passed.id : '');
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
    var sizeMap = { 'S': '15px', 'M': '17px', 'L': '19px', 'XL': '22px' };
    // Tables and the words under the drawings grow with the text.
    var tableSizeMap = { 'L': '16px', 'XL': '19px' };
    if (!Object.prototype.hasOwnProperty.call(sizeMap, savedSize)) savedSize = 'M';
    var lineHeightMap = { 'S': '1.8', 'M': '1.8', 'L': '1.85', 'XL': '1.9' };
    // Reference lists are 14px at M (assets/tw-mini.css, D-61);
    // scale them with the chosen size, never below 12px.
    var referenceSizeMap = { 'S': '12px', 'M': '14px', 'L': '16px', 'XL': '18px' };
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
        (tableSizeMap[s] ? '@media screen { article table.dn :is(th,td), article figcaption { font-size: ' + tableSizeMap[s] + ' !important; } }' : '') +
        '@media screen { ol.references li, article ol.references li, .prose-zh ol.references li, .prose-en ol.references li, #proseZh ol.references li, #proseEn ol.references li, #references+ol li { font-size: ' + (referenceSizeMap[s] || referenceSizeMap.M) + ' !important; line-height: 1.6 !important; } }';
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
      'background:#fff;border:1px solid var(--border, #e0dbd1);border-radius:8px;' +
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
