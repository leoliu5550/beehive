# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import re

import pytest
from bs4 import BeautifulSoup

from plane.utils.gitlab.markdown import html_to_markdown, linked_uploads, markdown_to_html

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
    monkeypatch.setattr("plane.utils.gitlab.markdown.validate_html_content", lambda html: (True, None, ""))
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
