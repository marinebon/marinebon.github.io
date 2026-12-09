/* content editor (Sveltia CMS, /admin/) — the blocks the toolbar offers beyond plain
   markdown, and the preview stylesheet. loaded by layouts/admin/list.html after the cms
   bundle. each block writes the same text a person would type by hand, so content made
   here, in an issue form or in a text editor is interchangeable:

     Figure    {{< fig src="…" alt="…" align="left" >}}caption{{< /fig >}}   layouts/shortcodes/fig.html
     Callout   > [!NOTE] optional title                                      _markup/render-blockquote.html
               > text
     YouTube   {{< youtube ID >}}                                            hugo's built-in shortcode

   a plain image needs no block: the toolbar's Image button writes ![alt](src "caption"),
   and #left / #right / #wide at the end of its source places it (_markup/render-image.html).

   previews are strings, so the cms sanitizes them; never build preview html by hand from
   field values in a dom node — with open authoring anyone can write an entry. */
(function () {
  'use strict';
  if (!window.CMS) return;

  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  };
  // a shortcode argument is double-quoted, so a double quote inside it would end it early
  var arg = function (s) { return String(s == null ? '' : s).replace(/"/g, '&quot;').trim(); };
  var unarg = function (s) { return String(s == null ? '' : s).replace(/&quot;/g, '"'); };

  // ── figure: an image with a placement and a caption ──────────────────────────
  var ALIGNS = [
    { label: 'In the text column (default)', value: '' },
    { label: 'Left, text wraps on the right', value: 'left' },
    { label: 'Right, text wraps on the left', value: 'right' },
    { label: 'Full width', value: 'wide' }
  ];
  CMS.registerEditorComponent({
    id: 'fig',
    label: 'Figure',
    icon: 'art_track',
    trigger: 'button',
    fields: [
      { name: 'src', label: 'Image', widget: 'image' },
      { name: 'alt', label: 'Alt text', widget: 'string', required: false,
        hint: 'What the image shows, for people who cannot see it.' },
      { name: 'align', label: 'Placement', widget: 'select', options: ALIGNS, default: '', required: false },
      { name: 'caption', label: 'Caption', widget: 'text', required: false,
        hint: 'Shown under the image. Markdown links and emphasis work.' },
      // set on the tool guides; kept so editing such a figure does not drop them
      { name: 'id', label: 'Anchor id (advanced)', widget: 'string', required: false },
      { name: 'marks', label: 'Numbered marks (advanced)', widget: 'string', required: false,
        hint: 'n@x,y in percent of the image, space-separated, e.g. 1@89,3.5 2@86,10' }
    ],
    // [\s\S] makes this a block; the caption is everything up to the closing tag
    pattern: /{{<\s*fig\s+([^>]*?)\s*>}}([\s\S]*?){{<\s*\/fig\s*>}}/,
    fromBlock: function (match) {
      var out = { src: '', alt: '', align: '', id: '', marks: '', caption: (match[2] || '').trim() };
      var re = /([a-z]+)="([^"]*)"/g, m;
      while ((m = re.exec(match[1] || ''))) {
        if (m[1] in out) out[m[1]] = unarg(m[2]);
      }
      return out;
    },
    toBlock: function (d) {
      d = d || {};
      var args = ['src', 'alt', 'align', 'id', 'marks'].filter(function (k) { return d[k]; })
        .map(function (k) { return k + '="' + arg(d[k]) + '"'; }).join(' ');
      return '{{< fig ' + args + ' >}}' + String(d.caption || '').trim() + '{{< /fig >}}';
    },
    toPreview: function (d) {
      d = d || {};
      var cls = 'fig' + (d.align ? ' placed placed--' + esc(d.align) : '');
      return '<figure class="' + cls + '"><div class="fig__frame"><img src="' + esc(d.src || '') +
        '" alt="' + esc(d.alt || '') + '"></div>' +
        (d.caption ? '<figcaption>' + esc(d.caption) + '</figcaption>' : '') + '</figure>';
    }
  });

  // ── callout: a github-style alert ────────────────────────────────────────────
  var TYPES = ['NOTE', 'TIP', 'IMPORTANT', 'WARNING', 'CAUTION'];
  CMS.registerEditorComponent({
    id: 'callout',
    label: 'Callout',
    icon: 'campaign',
    fields: [
      { name: 'type', label: 'Kind', widget: 'select', default: 'NOTE',
        options: TYPES.map(function (t) { return { label: t.charAt(0) + t.slice(1).toLowerCase(), value: t }; }) },
      { name: 'title', label: 'Heading', widget: 'string', required: false,
        hint: 'Optional. Leave empty to show the kind (Note, Tip, …).' },
      { name: 'text', label: 'Text', widget: 'text' }
    ],
    pattern: /^> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*([^\n]*)\n((?:>[^\n]*(?:\n|$))+)/im,
    fromBlock: function (match) {
      return {
        type: (match[1] || 'NOTE').toUpperCase(),
        title: (match[2] || '').trim(),
        text: (match[3] || '').replace(/^> ?/gm, '').trim()
      };
    },
    toBlock: function (d) {
      d = d || {};
      var body = String(d.text || '').trim().split('\n').map(function (l) { return ('> ' + l).trimEnd(); }).join('\n');
      return '> [!' + (d.type || 'NOTE') + ']' + (d.title ? ' ' + String(d.title).trim() : '') + '\n' + (body || '>');
    },
    toPreview: function (d) {
      d = d || {};
      var type = String(d.type || 'NOTE').toLowerCase();
      return '<aside class="callout callout--' + esc(type) + '"><p class="callout__title">' +
        esc(d.title || type.charAt(0).toUpperCase() + type.slice(1)) + '</p><p>' + esc(d.text || '') + '</p></aside>';
    }
  });

  // ── youtube: hugo's built-in embed ───────────────────────────────────────────
  CMS.registerEditorComponent({
    id: 'youtube',
    label: 'YouTube',
    icon: 'smart_display',
    fields: [
      { name: 'id', label: 'Video ID or link', widget: 'string',
        hint: 'The part after "v=" in the address, e.g. 39pzn1paZEA. A full link works too.' }
    ],
    pattern: /^{{<\s*youtube\s+(?:id=)?"?([\w-]{6,})"?\s*>}}$/m,
    fromBlock: function (match) { return { id: match[1] || '' }; },
    toBlock: function (d) {
      var raw = String((d && d.id) || '').trim();
      var m = raw.match(/(?:v=|youtu\.be\/|embed\/|shorts\/)([\w-]{6,})/);
      return '{{< youtube ' + (m ? m[1] : raw.replace(/[^\w-]/g, '')) + ' >}}';
    },
    toPreview: function (d) {
      var id = String((d && d.id) || '').replace(/[^\w-]/g, '');
      return id ? '<p><img src="https://i.ytimg.com/vi/' + id + '/hqdefault.jpg" alt="YouTube video ' + id + '"></p>' : '';
    }
  });

  // the preview pane reads like the site: same stylesheet, same .placed / .callout rules
  if (window.MBON_CMS && window.MBON_CMS.previewCss) {
    CMS.registerPreviewStyle(window.MBON_CMS.previewCss);
  }
})();
