# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import re

import pytest
from bs4 import BeautifulSoup

from beehive.utils.gitlab.markdown import (
    html_to_markdown,
    is_same_content,
    keep_source,
    linked_uploads,
    markdown_to_html,
)

pytestmark = pytest.mark.unit

SECRET = "0123456789abcdef0123456789abcdef"
PROJECT_URL = "https://gitlab.example.com/group/app"


@pytest.mark.parametrize(
    "markdown",
    [
        "# Title\n\nSome **bold**, *italic* and ~~gone~~ text with `code`.",
        "- one\n- two\n  - nested",
        "1. one\n2. two",
        "- [ ] open\n- [x] done",
        "> quoted\n>\n> twice",
        "```python\nif a < b:\n    print('*')\n```",
        "| a | b |\n| --- | --- |\n| 1 | 2 |",
        "[link](https://example.com)",
        "line one  \nline two",
        "---",
        "snake_case_name",
    ],
)
def test_round_trip(markdown):
    html = markdown_to_html(markdown)
    assert markdown_to_html(html_to_markdown(html)) == html
    assert html_to_markdown(html) == markdown


@pytest.mark.parametrize(
    "text",
    [
        "# not a title",
        "- not a list",
        "1. not a list",
        "> not a quote",
        "a * b * c",
        "<b>shown</b>",
        "a ` b ` c",
        "~~~",
    ],
)
def test_text_that_looks_like_markdown_stays_text(text):
    paragraph = BeautifulSoup("<p></p>", "html.parser").p
    paragraph.string = text
    html = markdown_to_html(html_to_markdown(str(paragraph)))
    assert html.startswith("<p>")
    assert BeautifulSoup(html, "html.parser").get_text() == text


def test_raw_html_in_markdown_is_shown_not_rendered():
    html = markdown_to_html('<script>alert(1)</script>\n\ntext <img src=x onerror="alert(1)">')
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find("script") is None and soup.find("img") is None
    assert "<script>alert(1)</script>" in soup.get_text()


def test_dangerous_link_is_not_a_link():
    assert "href" not in markdown_to_html("[x](javascript:alert(1))")


def test_nothing_left_after_sanitizing_is_not_the_raw_input(monkeypatch):
    monkeypatch.setattr("beehive.utils.gitlab.markdown.validate_html_content", lambda html: (True, None, ""))
    assert markdown_to_html("anything") == "<p></p>"


@pytest.mark.parametrize("markdown", ["", None])
def test_empty(markdown):
    assert markdown_to_html(markdown) == "<p></p>"
    assert html_to_markdown("<p></p>") == html_to_markdown(markdown) == ""


@pytest.mark.parametrize(
    "html",
    [
        "<p>/close</p>",
        "<p>text</p><p>/close</p>",
        "<p>text<br>/close</p>",
        "<p>text\n/close\n</p>",
        "<p>text\r\n/close</p>",
        "<p>/\rclose</p>",
        "<p><strong></strong>/close</p>",
        "<div>/close</div>",
        "/close",
        "<p><code>a\n/close\nb</code></p>",
        '<p><a href="x\n/close \ny">link</a></p>',
        '<p><a href="x" title="a\n\n/close\n\nb">link</a></p>',
        '<image-component src="https://example.com/a\n/close\nb"></image-component>',
        "<pre><code>```\n/close\n```</code></pre>",
        '<pre><code class="language-```">x\n/close\n</code></pre>',
        "<table><tr><td>/close</td></tr></table>",
        "<ul><li>/close</li></ul>",
        "<h1>/close</h1>",
    ],
)
def test_no_quick_action_can_run(html):
    markdown = html_to_markdown(html)
    assert "\r" not in markdown
    # What GitLab looks for, in versions that tell code blocks apart by a regular expression ...
    outside_code = re.sub(r"^```.+?\n```$", "", markdown, flags=re.MULTILINE | re.DOTALL)
    assert not re.search(r"^/close", outside_code, re.MULTILINE), markdown
    assert "close" in markdown


def test_code_keeps_a_line_that_looks_like_a_quick_action():
    assert html_to_markdown("<pre><code>/close</code></pre>") == "```\n/close\n```"


def test_escaped_quick_action_reads_the_same_in_plane():
    assert markdown_to_html(html_to_markdown("<p>/close</p>")) == "<p>/close</p>"


def test_task_list_uses_the_editors_markup():
    soup = BeautifulSoup(markdown_to_html("- [x] done\n- [ ] open"), "html.parser")
    assert soup.ul["data-type"] == "taskList"
    assert [(li["data-type"], li["data-checked"], li.get_text()) for li in soup.find_all("li")] == [
        ("taskItem", "true", "done"),
        ("taskItem", "false", "open"),
    ]
    editor = (
        '<ul data-type="taskList"><li data-type="taskItem" data-checked="true"><label><input type="checkbox">'
        "<span></span></label><div><p>done</p></div></li></ul>"
    )
    assert html_to_markdown(editor) == "- [x] done"


def test_images_are_imported_from_this_project_only():
    asked = []

    def import_upload(secret, name):
        asked.append((secret, name))
        return "an-id"

    html = markdown_to_html(
        f"![a](/uploads/{SECRET}/a%20b.png) ![b]({PROJECT_URL}/uploads/{SECRET}/b.png) "
        f"![c](https://elsewhere.example.com/uploads/{SECRET}/c.png)",
        import_upload=import_upload,
        project_url=PROJECT_URL,
    )
    assert asked == [(SECRET, "a b.png"), (SECRET, "b.png")]
    assert f'src="https://elsewhere.example.com/uploads/{SECRET}/c.png"' in html


def test_other_uploads_link_to_gitlab():
    html = markdown_to_html(f"[log](/uploads/{SECRET}/log.txt)", project_url=PROJECT_URL)
    assert f'href="{PROJECT_URL}/uploads/{SECRET}/log.txt"' in html


def test_linked_uploads():
    text = (
        f"[a](/uploads/{SECRET}/a%20b.pdf) ![film]({PROJECT_URL}/uploads/{SECRET}/film.mp4) "
        f"![no type](/uploads/{SECRET}/image) [again](/uploads/{SECRET}/a%20b.pdf)\n\n"
        f"`[code](/uploads/{SECRET}/code.pdf)` [other](https://elsewhere.example.com/uploads/{SECRET}/c.pdf)"
    )
    assert linked_uploads(text, PROJECT_URL) == [(SECRET, "a b.pdf"), (SECRET, "film.mp4")]
    assert linked_uploads(None, PROJECT_URL) == linked_uploads("text") == []


ASSET = "11111111-1111-4111-8111-111111111111"
UPLOAD = f"/uploads/{SECRET}/pic.png"
P = 'class="editor-paragraph-block" data-id="1"'

# (GitLab's Markdown, what Beehive's editor makes of its HTML)
IN_THE_EDITOR = {
    "nested list": (
        "1. one\n2. two\n   - nested\n\n* a\n* b",
        f'<ol class="tight" data-id="2"><li data-id="3"><p {P}>one</p></li><li><p {P}>two<br></p><ul><li>'
        f"<p {P}>nested</p></li></ul></li></ol><ul><li><p {P}>a</p></li><li><p {P}>b</p></li></ul><p {P}></p>",
    ),
    "tasks": (
        "* [x] done\n* [ ] todo",
        '<ul class="not-prose" data-type="taskList"><li data-checked="true" data-type="taskItem"><label>'
        f'<input type="checkbox" checked="checked"><span></span></label><div><p {P}>done</p></div></li>'
        '<li data-checked="false" data-type="taskItem"><label><input type="checkbox"><span></span></label>'
        f"<div><p {P}>todo</p></div></li></ul>",
    ),
    "table": (
        "| a | b |\n|:--|---|\n| 1 | `x\\|y` |",
        f'<table data-id="2"><tbody><tr style=""><th colspan="1" colwidth="150"><p {P}>a</p></th><th><p {P}>b</p></th>'
        f'</tr><tr><td><p {P}>1</p></td><td><p {P}><code spellcheck="false">x|y</code></p></td></tr></tbody></table>',
    ),
    "rule": (
        "Title\n===\n> quoted\n***\nend",
        f'<h1 data-id="2">Title</h1><blockquote data-id="3"><p {P}>quoted</p></blockquote>'
        f'<div class="py-4 border-strong-1" data-type="horizontalRule"><div></div></div><p {P}>end</p>',
    ),
    "line breaks": (
        "line one\nline two\\\nline three",
        f"<p {P}>line one<br>line two<br>line three</p>",
    ),
    "file": (
        f"see [report.txt](/uploads/{SECRET}/report.txt)",
        f'<p {P}>see <a href="{PROJECT_URL}/uploads/{SECRET}/report.txt" target="_blank">report.txt</a></p>',
    ),
    "image": (
        f"see ![pic]({UPLOAD}){{width=300}} there",
        f'<p {P}>see </p><image-component src="{ASSET}" alt="pic" width="237px" height="80px" id="{ASSET}" '
        f'aspectratio="3" alignment="left" status="pending"></image-component><p {P}> there</p>',
    ),
    "raw html": (
        "<details><summary>S</summary>\n\ninner\n\n</details>",
        f"<p {P}>&lt;details&gt;&lt;summary&gt;S&lt;/summary&gt;</p><p {P}>inner</p><p {P}>&lt;/details&gt;</p>",
    ),
    "link title": (
        '[a](https://example.com "T") and [b][1]\n\n[1]: https://example.com/b',
        f'<p {P}><a href="https://example.com">a</a> and <a href="https://example.com/b">b</a></p>',
    ),
}
in_the_editor = pytest.mark.parametrize("markdown, html", IN_THE_EDITOR.values(), ids=IN_THE_EDITOR)


def to_html(markdown):
    return markdown_to_html(markdown, import_upload=lambda secret, name: ASSET, project_url=PROJECT_URL)


def to_gitlab(source, html):
    markdown = html_to_markdown(html, upload_asset=lambda asset_id: UPLOAD, project_url=PROJECT_URL)
    return keep_source(source, markdown, PROJECT_URL)


@in_the_editor
def test_what_the_editor_does_to_a_text_is_not_an_edit(markdown, html):
    assert to_html(markdown) != html
    assert is_same_content(to_html(markdown), html)


@in_the_editor
def test_blocks_nobody_edited_stay_as_they_were_written(markdown, html):
    assert to_gitlab(markdown, html) == markdown
    before, _, addresses = markdown.partition("\n\n[1]:")
    edited = to_gitlab(markdown, f"<p>first</p>{html}<p>last</p>")
    assert edited == f"first\n\n{before}\n\nlast" + (f"\n\n[1]:{addresses}" if addresses else "")


@pytest.mark.parametrize(
    "html, other",
    [
        ("<p>a</p>", "<p>b</p>"),
        ("<p>a</p>", "<p><strong>a</strong></p>"),
        ("<p>a<br>b</p>", "<p>a</p><p>b</p>"),
        ("<p>a<br>b</p>", "<p>a<br><br>b</p>"),
        ("<p>a &lt;b&gt;</p>", "<p>a b</p>"),
        ("<ul><li>a</li><li>b</li></ul>", "<ul><li>a<ul><li>b</li></ul></li></ul>"),
        ("<ul><li>a</li></ul>", "<ol><li>a</li></ol>"),
        ("<pre><code>a\nb</code></pre>", "<pre><code>a\n\nb</code></pre>"),
        (f'<image-component src="{ASSET}"></image-component>', "<p></p>"),
        (
            '<mention-component entity_identifier="1"></mention-component>',
            '<mention-component entity_identifier="2"></mention-component>',
        ),
        (
            '<ul data-type="taskList"><li data-type="taskItem" data-checked="true">a</li></ul>',
            '<ul data-type="taskList"><li data-type="taskItem" data-checked="false">a</li></ul>',
        ),
    ],
)
def test_an_edit_is_an_edit(html, other):
    assert not is_same_content(html, other)


def test_only_the_edited_block_is_rewritten():
    source = "Title\n===\n* a\n* b\n\n<b>raw</b>\n\n***\n| a |\n|--|"
    html = (
        "<h1>Title</h1><ul><li><p>a</p></li><li><p>c</p></li></ul><p>&lt;b&gt;raw&lt;/b&gt;</p>"
        '<div data-type="horizontalRule"><div></div></div><table><tbody><tr><th><p>a</p></th></tr></tbody></table>'
    )
    assert to_gitlab(source, html) == "Title\n===\n\n- a\n- c\n\n<b>raw</b>\n\n***\n| a |\n|--|"


def test_blocks_are_not_kept_where_they_would_mean_something_else():
    # After a list, indented code is a part of it
    markdown = to_gitlab("text\n\n    code", "<ul><li><p>text</p></li></ul><pre><code>code</code></pre>")
    assert markdown == "- text\n\n```\ncode\n```"


def test_a_kept_block_cannot_run_a_quick_action():
    assert to_gitlab("one\n/close", "<p>one<br>/close</p><p>two</p>") == "one  \n\\/close\n\ntwo"
    assert "\n/close" not in to_gitlab("[a][1]\n\n[1]:\n/close", '<p><a href="/close">a</a></p>')


def test_image_text_is_kept_and_cannot_break_out():
    markdown = f"![a \\] \\[b\\](x) \\`c]({UPLOAD})"
    html = to_html(markdown)
    assert BeautifulSoup(html, "html.parser").find("image-component")["alt"] == "a ] [b](x) `c"
    assert html_to_markdown(html, upload_asset=lambda asset_id: UPLOAD) == markdown


def test_only_uploads_of_this_project_become_relative():
    other = f"https://elsewhere.example.com/uploads/{SECRET}/a.txt"
    html = f'<p><a href="{PROJECT_URL}/uploads/{SECRET}/a.txt">a</a> <a href="{other}">b</a></p>'
    assert html_to_markdown(html, project_url=PROJECT_URL) == f"[a](/uploads/{SECRET}/a.txt) [b]({other})"


def test_a_block_of_invisible_text():
    assert to_gitlab("\u00a0\n\n* a", "<ul><li><p>a</p></li></ul><p>b</p>") == "* a\n\nb"
