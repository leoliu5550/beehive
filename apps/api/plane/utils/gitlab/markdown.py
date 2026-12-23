# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Converts between the HTML of Plane's editor and GitLab's Markdown"""

# Python imports
import mimetypes
import re
from urllib.parse import quote, unquote

# Third party imports
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from markdownify import MarkdownConverter

# Module imports
from plane.utils.content_validator import validate_html_content

# "/close" and the like at the start of a line are commands GitLab would run as the token's user
QUICK_ACTION = re.compile(r"^/(?=[a-zA-Z])", re.MULTILINE)
# Text that would start raw HTML or code
INLINE_SYNTAX = re.compile(r"<(?=[a-zA-Z/!?])|`")
# Text that would start a heading, list, quote or code block
BLOCK_SYNTAX = re.compile(r"^(\s*)(#{1,6}\s|[-+]\s|>|~~~)", re.MULTILINE)
NUMBERED_ITEM = re.compile(r"^(\s*\d{1,9})([.)]\s)", re.MULTILINE)
LANGUAGE = re.compile(r"language-([\w+#.-]+)")

UPLOAD_PATH = re.compile(r"/uploads/(?P<secret>[0-9a-f]{32})/(?P<name>[^/?#]+)")
# ![image](/uploads/...){width=600 height=400}
IMAGE_SIZE = re.compile(r"\A\{(?:width|height)=[^}\n]*\}")
TASK_MARKER = re.compile(r"\A\s*\[([ xX])\]\s+")

# Raw HTML in the Markdown is shown as text, never rendered
_markdown = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])


def _code_language(pre):
    code = pre.find("code")
    for name in (code.get("class") or []) if code else []:
        if match := LANGUAGE.fullmatch(name):
            return match[1]
    return ""


class _Converter(MarkdownConverter):
    def escape(self, text, parent_tags):
        # Not called for code, where none of this means anything
        text = INLINE_SYNTAX.sub(r"\\\g<0>", super().escape(text, parent_tags))
        return NUMBERED_ITEM.sub(r"\1\\\2", BLOCK_SYNTAX.sub(r"\1\\\2", text))

    def convert_img(self, el, text, parent_tags):
        # Also inside headings and table cells, where the default keeps only the alt text
        return f"![{el.get('alt') or ''}]({el.get('src') or ''})"

    def convert_li(self, el, text, parent_tags):
        if el.get("data-type") == "taskItem":
            mark = "x" if el.get("data-checked") == "true" else " "
            text = f"[{mark}] {text.strip()}"
        return super().convert_li(el, text, parent_tags)

    def convert_input(self, el, text, parent_tags):
        # The checkbox of a task item, which the marker above stands for
        return ""

    def convert_code(self, el, text, parent_tags):
        return super().convert_code(el, text if "pre" in parent_tags else text.replace("\n", " "), parent_tags)

    def convert_pre(self, el, text, parent_tags):
        fence = "```"
        if fence in text:
            # The code must not be able to end its own block. Older GitLab versions find the end of a
            # block with a regular expression that ignores the longer fence, hence the space.
            fence = "`" * (max(len(run) for run in re.findall("`+", text)) + 1)
            text = QUICK_ACTION.sub(" /", text)
        text = text.strip("\n")
        return f"\n\n{fence}{_code_language(el)}\n{text}\n{fence}\n\n" if text else ""


def _escape_quick_actions(markdown):
    """Whatever a line came from (text, a link's address, a title), it must not be a command"""
    lines = markdown.replace("\r", "").split("\n")
    code = set()
    for token in _markdown.parse("\n".join(lines)):
        if token.type == "fence":
            code.update(range(*token.map))
    return "\n".join(line if number in code else QUICK_ACTION.sub(r"\\/", line) for number, line in enumerate(lines))


def html_to_markdown(html, upload_asset=None, mention=None):
    """
    upload_asset(asset id) returns the GitLab path of an image of the editor, or None.
    mention(user id) returns the text a mention of a Plane user becomes.
    """
    soup = BeautifulSoup(html or "", "html.parser")
    for element in soup.find_all("mention-component"):
        user_id = element.get("entity_identifier")
        element.replace_with((mention(user_id) if mention and user_id else None) or "someone")
    for image in soup.find_all("image-component"):
        source = image.get("src") or ""
        if not source.startswith(("http://", "https://")):
            source = upload_asset(source) if upload_asset and source else None
        if source:
            # In a paragraph, as it is a block of its own in the editor
            paragraph = soup.new_tag("p")
            paragraph.append(soup.new_tag("img", src=source, alt="image"))
            image.replace_with(paragraph)
        else:
            image.decompose()
    converter = _Converter(heading_style="ATX", bullets="-", escape_underscores=False)
    return _escape_quick_actions(converter.convert_soup(soup).strip())


def markdown_to_html(markdown, import_upload=None, project_url=""):
    """
    import_upload(secret, filename) returns the id of the asset an uploaded image became, or None.
    project_url is the address of the GitLab project, which upload paths are relative to.
    """

    def upload_of(address):
        # Not just any address that looks like it: it may be on another server
        return UPLOAD_PATH.fullmatch(address.removeprefix(project_url)) if address else None

    soup = BeautifulSoup(_markdown.render(markdown or ""), "html.parser")
    for item in soup.find_all("li"):
        # The text sits in a paragraph when the list is loose
        text = item.find(string=lambda value: value.strip())
        match = TASK_MARKER.match(text) if text else None
        if not match:
            continue
        item["data-type"] = "taskItem"
        item["data-checked"] = "true" if match[1].lower() == "x" else "false"
        item.parent["data-type"] = "taskList"
        text.replace_with(TASK_MARKER.sub("", text, count=1))
    for image in soup.find_all("img"):
        following = image.next_sibling
        if isinstance(following, str) and IMAGE_SIZE.match(following):
            rest = IMAGE_SIZE.sub("", following)
            following.replace_with(rest) if rest.strip() else following.extract()
        upload = upload_of(image.get("src"))
        asset_id = import_upload(upload["secret"], unquote(upload["name"])) if upload and import_upload else None
        if asset_id:
            component = soup.new_tag("image-component", id=str(asset_id), src=str(asset_id))
            # An image is a block of its own in the editor
            parent = image.parent
            if parent.name == "p" and len(parent.contents) == 1:
                parent.replace_with(component)
            else:
                image.replace_with(component)
        elif upload:
            image["src"] = f"{project_url}{upload[0]}"
    for link in soup.find_all("a"):
        if upload := upload_of(link.get("href")):
            link["href"] = f"{project_url}{upload[0]}"
    is_valid, _, clean = validate_html_content(str(soup).strip())
    if not is_valid:
        raise ValueError("The content could not be converted")
    # Never the unsanitized HTML, also when nothing is left of it
    return clean or "<p></p>"


def upload_markdown_path(path):
    """The address of an upload, from its "<secret>/<filename>" """
    return f"/uploads/{quote(path)}"


def linked_uploads(markdown, *addresses):
    """
    The (secret, file name) of each upload a text links to or shows. addresses are those GitLab serves the uploads
    of the project under, next to the plain "/uploads/...".
    """
    if "/uploads/" not in (markdown or ""):
        return []
    found = {}
    for element in BeautifulSoup(_markdown.render(markdown), "html.parser").find_all(["a", "img"]):
        address = element.get("href") or element.get("src") or ""
        for start in ("", *addresses):
            upload = UPLOAD_PATH.fullmatch(address.removeprefix(start)) if address.startswith(start) else None
            # Longer names do not exist
            if upload and len(unquote(upload["name"]).encode()) <= 255:
                if element.name == "img" and mimetypes.guess_type(unquote(upload["name"]))[0] is None:
                    # Shown as an image, so taken for one. A video is written like this too.
                    break
                found[(upload["secret"], unquote(upload["name"]))] = None
                break
    return list(found)
