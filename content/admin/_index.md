---
title: Content editor
# the Sveltia CMS admin page: layouts/admin/list.html is the page itself and
# layouts/admin/list.json builds its configuration (/admin/index.json) from data/cms.yaml
outputs: [html, json]
sitemap:
  disable: true
build:
  list: never
---
