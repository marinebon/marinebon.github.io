#!/usr/bin/env python3
"""
Tests for scripts/issue_to_content.py — one small fixture per rule.

Run from the repo root (needs pyyaml, like the script):
  python3 -m unittest discover -s scripts/tests -v

No network: every test passes a fake `fetch` to ImageImporter.
"""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import issue_to_content as itc  # noqa: E402

UUID_1 = "https://github.com/user-attachments/assets/fa7ecbf0-7075-49c6-a133-88fce55e786e"
UUID_2 = "https://github.com/user-attachments/assets/23bd0d74-d0a4-4f2a-8571-87afb10081ff"
UUID_3 = "https://github.com/user-attachments/assets/aa0228e0-8dc7-4a82-83cb-6ee85fc3c422"

# the banner field of issue #17, verbatim: github wrote three dragged photos as html
ISSUE_17_BANNER = (
    f'<img width="1600" height="1200" alt="1795452320020" src="{UUID_1}" />\n'
    f'<img width="2045" height="1536" alt="1795452322887" src="{UUID_2}" />\n'
    f'<img width="2045" height="1536" alt="1795452322960" src="{UUID_3}" />'
)

def fake_fetch(ctype="image/jpeg", fail=()):
    """A fetch that never touches the network; urls in `fail` raise like a 404."""
    def fetch(url):
        if url in fail:
            raise OSError("HTTP Error 404: Not Found")
        return b"\xff\xd8fake", ctype, url
    return fetch

class TmpCwd(unittest.TestCase):
    """Run each test in an empty directory, since the importer writes under static/."""
    def setUp(self):
        self._old = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

class FindImages(unittest.TestCase):
    def test_markdown_image(self):
        (im,) = itc.find_images(f"![a reef]({UUID_1})")
        self.assertEqual((im["url"], im["alt"], im["align"]), (UUID_1, "a reef", ""))

    def test_html_img_url_has_no_trailing_quote(self):
        # regression, issue #17: the old pattern kept the closing quote -> every download 404'd
        urls = [im["url"] for im in itc.find_images(ISSUE_17_BANNER)]
        self.assertEqual(urls, [UUID_1, UUID_2, UUID_3])

    def test_html_img_single_quotes_and_entities(self):
        (im,) = itc.find_images("<img alt='Tom &amp; Jerry' src='https://x.org/a.png?x=1&amp;y=2'>")
        self.assertEqual((im["url"], im["alt"]), ("https://x.org/a.png?x=1&y=2", "Tom & Jerry"))

    def test_bare_attachment_url(self):
        (im,) = itc.find_images(f"here it is: {UUID_2} thanks")
        self.assertEqual(im["url"], UUID_2)

    def test_each_reference_found_once_in_document_order(self):
        text = f'![x]({UUID_2})\n<img src="{UUID_1}" />\n{UUID_3}'
        self.assertEqual([im["url"] for im in itc.find_images(text)], [UUID_2, UUID_1, UUID_3])

    def test_align_from_url_fragment(self):
        (im,) = itc.find_images(f"![x]({UUID_1}#left)")
        self.assertEqual((im["url"], im["align"]), (UUID_1, "left"))

    def test_align_from_html_attribute(self):
        (im,) = itc.find_images(f'<img align="right" src="{UUID_1}" />')
        self.assertEqual(im["align"], "right")

    def test_unknown_fragment_stays_on_url(self):
        (im,) = itc.find_images("![x](https://x.org/a.png#section)")
        self.assertEqual((im["url"], im["align"]), ("https://x.org/a.png#section", ""))

    def test_markdown_title_is_caption(self):
        (im,) = itc.find_images(f'![x]({UUID_1} "Divers at work")')
        self.assertEqual(im["title"], "Divers at work")

class ImageExt(unittest.TestCase):
    def test_content_type_wins_over_extensionless_url(self):
        # regression: attachment urls have no extension, so jpegs were saved as .png
        self.assertEqual(itc.image_ext("image/jpeg", UUID_1, UUID_1), ".jpg")

    def test_falls_back_to_final_url_path(self):
        self.assertEqual(itc.image_ext("application/octet-stream", "https://s3/x/735-abc.jpeg?sig=1", UUID_1), ".jpg")

    def test_not_an_image(self):
        self.assertEqual(itc.image_ext("text/html", UUID_1, UUID_1), "")

class Importer(TmpCwd):
    def test_names_follow_import_order(self):
        imp = itc.ImageImporter("static/img/news", "my-post", fake_fetch())
        self.assertEqual([imp.save(u) for u in (UUID_1, UUID_2)],
                         ["img/news/my-post.jpg", "img/news/my-post-2.jpg"])
        self.assertTrue(os.path.exists("static/img/news/my-post-2.jpg"))

    def test_same_url_downloaded_once(self):
        imp = itc.ImageImporter("static/img/news", "p", fake_fetch())
        self.assertEqual(imp.save(UUID_1), imp.save(UUID_1))
        self.assertEqual(len(imp.saved), 1)

    def test_failure_is_counted_and_reported(self):
        imp = itc.ImageImporter("static/img/news", "p", fake_fetch(fail={UUID_2}))
        imp.save(UUID_1); imp.save(UUID_2)
        self.assertEqual((imp.found, len(imp.saved), len(imp.failed)), (2, 1, 1))
        self.assertIn("Imported 1 of 2 images", imp.note())
        self.assertIn(UUID_2, imp.note())

    def test_non_image_response_is_a_failure(self):
        imp = itc.ImageImporter("static/img/news", "p", fake_fetch(ctype="text/html"))
        self.assertEqual(imp.save(UUID_1), "")
        self.assertEqual(len(imp.failed), 1)

    def test_note_when_all_land_and_when_none_given(self):
        imp = itc.ImageImporter("static/img/news", "p", fake_fetch())
        self.assertEqual(imp.note(), "")
        imp.save(UUID_1)
        self.assertEqual(imp.note(), "Imported 1 of 1 image.")

class LocalizeBody(TmpCwd):
    def imp(self, **kw):
        return itc.ImageImporter("static/img/news", "post", fake_fetch(**kw))

    def test_inline_attachment_is_rewritten_in_place(self):
        body = f"Intro.\n\n![Divers]({UUID_1})\n\nOutro."
        self.assertEqual(itc.localize_images(body, self.imp()),
                         "Intro.\n\n![Divers](/img/news/post.jpg)\n\nOutro.")

    def test_html_img_becomes_markdown_with_align(self):
        body = f'Text <img width="800" alt="Reef" align="left" src="{UUID_1}" /> more.'
        self.assertEqual(itc.localize_images(body, self.imp()),
                         "Text ![Reef](/img/news/post.jpg#left) more.")

    def test_caption_and_fragment_survive(self):
        body = f'![Reef]({UUID_1}#wide "Photo: A. Diver")'
        self.assertEqual(itc.localize_images(body, self.imp()),
                         '![Reef](/img/news/post.jpg#wide "Photo: A. Diver")')

    def test_junk_alt_from_github_is_dropped(self):
        body = f'<img alt="1795452320020" src="{UUID_1}" /> ![image]({UUID_2}) ![IMG_2031.JPG]({UUID_3})'
        self.assertEqual(itc.localize_images(body, self.imp()),
                         "![](/img/news/post.jpg) ![](/img/news/post-2.jpg) ![](/img/news/post-3.jpg)")

    def test_other_remote_and_local_images_untouched(self):
        body = "![logo](https://geobon.org/logo.png) and ![x](/img/photos/y.jpg)"
        imp = self.imp()
        self.assertEqual(itc.localize_images(body, imp), body)
        self.assertEqual(imp.found, 0)

    def test_failed_attachment_is_left_as_written(self):
        body = f"![a]({UUID_1})"
        imp = self.imp(fail={UUID_1})
        self.assertEqual(itc.localize_images(body, imp), body)
        self.assertEqual(len(imp.failed), 1)

class Summarize(unittest.TestCase):
    def test_real_summary_is_kept(self):
        self.assertEqual(itc.summarize("A short one.", "Body."), "A short one.")

    def test_placeholders_fall_back_to_body(self):
        for junk in ("n/a", "N/A", "na", "-", "", "_No response_", "TBD", "none"):
            self.assertEqual(itc.summarize(junk, "First sentence. Second."), "First sentence. Second.", junk)

    def test_fallback_strips_markdown(self):
        body = "## Head\n\n![x](/img/a.jpg)\n\nMBON met in [Bruges](https://x.org), **Belgium**."
        self.assertEqual(itc.summarize("n/a", body), "Head MBON met in Bruges, Belgium.")

    def test_fallback_cuts_at_a_sentence(self):
        body = "One sentence that is fairly long and sets the scene for the post. " * 6
        out = itc.summarize("n/a", body, limit=150)
        self.assertTrue(out.endswith("post."))
        self.assertLessEqual(len(out), 150)

class BuildNews(TmpCwd):
    def build(self, d, **kw):
        fetch, old = fake_fetch(**kw), itc.http_fetch
        itc.http_fetch = fetch
        try:
            return itc.build_news(d)
        finally:
            itc.http_fetch = old

    def test_issue_17_three_html_photos_all_land(self):
        # regression, issue #17 -> PR #18: 3 photos dragged in, 0 imported, workflow green
        d = {"title": "MBON at the World Conference Marine Biodiversity 2026",
             "date": "2026-12-09", "summary": "n/a",
             "body": "MBON participated in the 7th World Conference on Marine Biodiversity.",
             "image": ISSUE_17_BANNER}
        section, slug, fm, body, imp = self.build(d)
        stem = "img/news/mbon-at-the-world-conference-marine-biodiversity-2026"
        self.assertEqual(section, "news")
        self.assertEqual(fm["banner"], f"{stem}.jpg")
        self.assertEqual(fm["summary"], "MBON participated in the 7th World Conference on Marine Biodiversity.")
        self.assertEqual(body,
            "MBON participated in the 7th World Conference on Marine Biodiversity."
            f"\n\n![](/{stem}-2.jpg)\n\n![](/{stem}-3.jpg)")
        self.assertEqual((imp.found, len(imp.saved), imp.note()), (3, 3, "Imported 3 of 3 images."))

    def test_banner_field_first_then_body_images_in_place(self):
        d = {"title": "Post", "summary": "s",
             "body": f"Para one.\n\n![Reef]({UUID_2}#right)\n\nPara two.", "image": f"![b]({UUID_1})"}
        _, _, fm, body, _ = self.build(d)
        self.assertEqual(fm["banner"], "img/news/post.jpg")
        self.assertEqual(body, "Para one.\n\n![Reef](/img/news/post-2.jpg#right)\n\nPara two.")

    def test_first_body_image_doubles_as_banner_when_none_given(self):
        d = {"title": "Post", "summary": "s", "body": f"Hi.\n\n![Reef]({UUID_1}#left)", "image": "_No response_"}
        _, _, fm, body, _ = self.build(d)
        self.assertEqual(fm["banner"], "img/news/post.jpg")
        self.assertIn("![Reef](/img/news/post.jpg#left)", body)

    def test_no_images_no_banner(self):
        _, _, fm, body, imp = self.build({"title": "Post", "summary": "s", "body": "Just text."})
        self.assertNotIn("banner", fm)
        self.assertEqual((body, imp.found, imp.note()), ("Just text.", 0, ""))

class BuildTool(TmpCwd):
    def test_image_field_sets_image_under_products(self):
        old, itc.http_fetch = itc.http_fetch, fake_fetch(ctype="image/png")
        try:
            _, slug, fm, _, _ = itc.build_tool({"title": "My Tool", "summary": "s", "image": f'<img src="{UUID_1}" />'})
        finally:
            itc.http_fetch = old
        self.assertEqual(fm["image"], "img/products/my-tool.png")

if __name__ == "__main__":
    unittest.main()
