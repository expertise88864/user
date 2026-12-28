/* Optional support UI; loaded only by the deferred shared enhancement. */
(function () {
  const DN = window.DN;
  // Pre-set Ko-fi + 街口支付 URLs (replace BMC entirely — Ko-fi is 0% commission)
  DN.KOFI_URL = 'https://ko-fi.com/expertise88864';
  DN.JKO_URL = 'https://service.jkopay.com/r/transfer?j=Transfer:901070305';

  // exposed as DN.KOFI_URL / DN.JKO_URL but only used on /support itself.
  DN.SUPPORT_PROVIDER = '街口支付';

  function supportPageUrl() {
    return DN.detectLang() === 'en' && DN.SUPPORT_URL === '/support' ? '/en/support' : DN.SUPPORT_URL;
  }

  function coffeeIcon(size, hidden) {
    var namespace = 'http://www.w3.org/2000/svg';
    var icon = document.createElementNS(namespace, 'svg');
    var attributes = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '2.2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
    Object.keys(attributes).forEach(function (name) { icon.setAttribute(name, attributes[name]); });
    if (hidden) icon.setAttribute('aria-hidden', 'true');
    ['M18 8h1a4 4 0 0 1 0 8h-1', 'M2 8h16v9a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8z'].forEach(function (d) {
      var shape = document.createElementNS(namespace, 'path');
      shape.setAttribute('d', d); icon.appendChild(shape);
    });
    [6, 10, 14].forEach(function (x) {
      var line = document.createElementNS(namespace, 'line');
      line.setAttribute('x1', x); line.setAttribute('y1', '1');
      line.setAttribute('x2', x); line.setAttribute('y2', '4'); icon.appendChild(line);
    });
    return icon;
  }

  function textBlock(tag, style, zh, en, parent) {
    var node = document.createElement(tag);
    node.style.cssText = style;
    node.setAttribute('data-zh', zh); node.setAttribute('data-en', en);
    node.textContent = zh; parent.appendChild(node);
    return node;
  }

  DN.injectBMCFooter = function () {
    if (!DN.SUPPORT_URL) return;   // 等待 ezPay 審核中,先不注入
    if (document.getElementById('dn-bmc-footer')) return;
    var footer = document.querySelector('footer');
    if (!footer) return;
    var section = document.createElement('section');
    section.id = 'dn-bmc-footer';
    // Same three columns as the "For physicians" band above it on the home and
    // list pages; as wide as the text on an article. Styles: dn-below-fold.css.
    section.className = document.querySelector('#proseZh,#proseEn,article.prose,article .prose') ? 'dn-coffee' : 'dn-coffee dn-coffee-wide';
    var card = document.createElement('div');
    section.appendChild(card);
    var head = document.createElement('div');
    card.appendChild(head);
    textBlock('div', '', '如果這個網站對您有幫助', 'If this site has helped you', head);
    textBlock('h3', '', '請我喝杯咖啡', 'Buy me a coffee', head);
    var paragraph = textBlock('p', '',
      '所有衛教文章與量表計算器都<strong>免費</strong>。本贊助為讀者自願性的內容打賞，<strong>非醫療服務費用</strong>，不涉及任何醫療諮詢、診斷或治療。',
      'All articles and calculators are free. This support is a voluntary content tip, not a medical-service fee, and does not involve any medical consultation, diagnosis, or treatment.', card);
    paragraph.textContent = '';
    ['所有衛教文章與量表計算器都', '免費', '。本贊助為讀者自願性的內容打賞，', '非醫療服務費用', '，不涉及任何醫療諮詢、診斷或治療。'].forEach(function (text, index) {
      if (index % 2) {
        var strong = document.createElement('strong'); strong.textContent = text; paragraph.appendChild(strong);
      } else paragraph.appendChild(document.createTextNode(text));
    });
    var footerLink = document.createElement('a');
    footerLink.setAttribute('href', supportPageUrl());
    footerLink.setAttribute('data-bmc-footer-link', '');
    footerLink.appendChild(coffeeIcon(16, false));
    textBlock('span', '', '贊助本站', 'Support this site', footerLink);
    card.appendChild(footerLink);
    // This card is a sibling of the observed footer, and idle insertion can
    // happen after both global language retries. Render its language now.
    DN.applyTextOnly(DN.detectLang(), section);
    footer.parentNode.insertBefore(section, footer);

    if (typeof gtag === 'function') {
      var link = section.querySelector('[data-bmc-footer-link]');
      if (link) link.addEventListener('click', function () {
        try { gtag('event', 'support_click', { source: 'footer', page_path: location.pathname }); } catch (e) {}
      });
    }
  };

  // 2026-10-17 — header support pill retired (user decision): the homepage /
  // footer support note is the only entry point, so only the footer card is injected.
  DN.injectSupportUI = function () {
    DN.injectBMCFooter();
  };

})();
