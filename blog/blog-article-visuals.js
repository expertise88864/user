/* Article images: sizes, lazy loading and the click-to-zoom overlay. Loaded on demand by
   DN.ensureArticleVisualBundle in blog-shared.js. (The in-page cover drawings were removed
   with the 2026-12 redesign; share images are separate files.) */
(function () {
  'use strict';
  var DN = window.DN = window.DN || {};

  DN.enhanceArticleImages = function () {
    if (document.getElementById('dn-img-css')) return;
    var st = document.createElement('style');
    st.id = 'dn-img-css';
    st.textContent =
      '/* Article images — make them substantial */' +
      '.prose img, article.max-w-3xl img:not(.no-zoom){' +
      '  display:block;width:100%;max-width:760px;height:auto;' +
      '  margin:24px auto;border-radius:12px;' +
      '  box-shadow:0 4px 14px -8px rgba(15,23,42,.15);' +
      '  cursor:zoom-in;' +
      '}' +
      '.prose svg, article.max-w-3xl svg{' +
      '  display:block;max-width:100%;height:auto;margin:20px auto;' +
      '}' +
      '/* Infographic SVG containers */' +
      '.infographic, .types-grid, .wave-card{' +
      '  max-width:100%;' +
      '}' +
      '/* Lightbox overlay (simple click-to-zoom) */' +
      '.dn-img-lightbox{position:fixed;inset:0;background:rgba(15,23,42,.92);z-index:9999;display:none;align-items:center;justify-content:center;padding:24px;cursor:zoom-out}' +
      '.dn-img-lightbox.open{display:flex}' +
      '.dn-img-lightbox img{max-width:96%;max-height:96vh;border-radius:8px;box-shadow:0 24px 60px rgba(0,0,0,.5)}';
    document.head.appendChild(st);

    // Patch each article image with missing attrs
    var imgs = document.querySelectorAll('.prose img, article.max-w-3xl img:not(.no-zoom)');
    imgs.forEach(function (img) {
      if (!img.hasAttribute('loading')) img.setAttribute('loading', 'lazy');
      if (!img.hasAttribute('decoding')) img.setAttribute('decoding', 'async');
      // Provide a sensible default width/height to reduce CLS — only if missing
      if (!img.hasAttribute('width') && !img.hasAttribute('height')) {
        img.setAttribute('width', '760');
        img.setAttribute('height', '480');
        img.style.aspectRatio = 'auto'; // let actual image dictate after load
      }
    });

    // Click-to-zoom lightbox
    var box = document.createElement('div');
    box.className = 'dn-img-lightbox';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-label', '圖片預覽');
    box.tabIndex = -1;
    box.innerHTML = '<img alt="" />';
    document.body.appendChild(box);
    var bigImg = box.querySelector('img');
    bigImg.setAttribute('decoding', 'async');
    imgs.forEach(function (img) {
      img.addEventListener('click', function () {
        bigImg.src = img.currentSrc || img.src;
        bigImg.alt = img.alt || '';
        box.classList.add('open');
        box.focus();
      });
    });
    box.addEventListener('click', function () { box.classList.remove('open'); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') box.classList.remove('open');
    });
  };

})();
