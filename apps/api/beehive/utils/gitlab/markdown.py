# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Converts between the HTML of Beehive's editor and GitLab's Markdown"""

# Python imports
import mimetypes
import re
from difflib import SequenceMatcher
from urllib.parse import quote, unquote

# Third party imports
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from markdown_it.renderer import RendererHTML
from markdownify import MarkdownConverter

# Module imports
from beehive.utils.content_validator import validate_html_content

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
# Text that would end the description of an image, or format it
IMAGE_TEXT_SYNTAX = re.compile(r"[\\\[\]*`<]")

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
IMAGES = ("img", "image-component")
BLOCKS = ("p", *HEADINGS, "ul", "ol", "li", "blockquote", "pre", "table", "hr")
# What an image can be in, but not when it is a block
TEXT_CONTAINERS = ("p", *HEADINGS, "a", "strong", "em", "s", "u", "span")


class _Renderer(RendererHTML):
    def renderInlineAsText(self, tokens, options, env):
        # The text of an image. The default leaves out characters that are escaped.
        render = super().renderInlineAsText
        return "".join(
            token.content if token.type == "text_special" else render([token], options, env) for token in tokens or []
        )


# Raw HTML in the Markdown is shown as text, never rendered
_markdown = MarkdownIt("commonmark", {"html": False}, renderer_cls=_Renderer).enable(["table", "strikethrough"])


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
        alt = IMAGE_TEXT_SYNTAX.sub(r"\\\g<0>", " ".join((el.get("alt") or "").split()))
        return f"![{alt}]({el.get('src') or ''})"

    def convert_td(self, el, text, parent_tags):
        return super().convert_td(el, text.replace("|", r"\|"), parent_tags)

    def convert_th(self, el, text, parent_tags):
        return super().convert_th(el, text.replace("|", r"\|"), parent_tags)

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


def _drop_size(image):
    following = image.next_sibling
    if isinstance(following, str) and IMAGE_SIZE.match(following):
        rest = IMAGE_SIZE.sub("", following)
        following.replace_with(rest) if rest.strip() else following.extract()


def _is_blank(node):
    return node.name == "br" or (isinstance(node, str) and not node.strip())


def _lift_image(soup, image):
    """Move an image out of the paragraph or heading it is in, which is split in two"""
    while image.parent.name in TEXT_CONTAINERS:
        parent = image.parent
        rest = soup.new_tag(parent.name, attrs=dict(parent.attrs))
        rest.extend(list(image.next_siblings))
        parent.insert_after(image, rest)
        for part in (parent, rest):
            if not part.get_text(strip=True) and not part.find(IMAGES):
                part.decompose()
    image.wrap(soup.new_tag("p"))


def _strip_end(block):
    while block.contents and _is_blank(block.contents[-1]):
        block.contents[-1].extract()


def _normalize(soup, lift_all_images=False):
    """
    Bring the HTML of an import and what the editor makes of it to the same form. The editor puts the text of list
    items in paragraphs and images outside of them, and has its own markup for rules and tasks.
    """
    for rule in soup.find_all("div", attrs={"data-type": "horizontalRule"}):
        rule.replace_with(soup.new_tag("hr"))
    for item in soup.find_all("li", attrs={"data-type": "taskItem"}):
        for label in item.find_all("label", recursive=False):
            label.decompose()
        for content in item.find_all("div", recursive=False):
            content.unwrap()
    for image in soup.find_all(IMAGES):
        # Every image is a block in the editor. Only what never was in it has one within a text.
        if lift_all_images or image.name != "img" or image.parent.name not in TEXT_CONTAINERS:
            _lift_image(soup, image)
    for block in soup.find_all(BLOCKS):
        while block.previous_sibling is not None and _is_blank(block.previous_sibling):
            block.previous_sibling.extract()
        if block.name != "pre":
            _strip_end(block)
    for item in soup.find_all("li"):
        first, second = (*item.contents, None, None)[:2]
        # A tight list. Text after another block has to stay a paragraph.
        if first is not None and first.name == "p" and (second is None or second.name != "p"):
            first.unwrap()
    for item_list in soup.find_all(["ul", "ol"]):
        previous = item_list.previous_sibling
        if previous is not None and previous.name == item_list.name:
            # Markdown has no two lists in a row
            previous.extend(list(item_list.contents))
            item_list.decompose()


def html_to_markdown(html, upload_asset=None, mention=None, project_url=""):
    """
    upload_asset(asset id) returns the GitLab path of an image of the editor, or None.
    mention(user id) returns the text a mention of a Beehive user becomes.
    project_url is the address of the GitLab project, which upload paths are made relative to.
    """
    soup = BeautifulSoup(html or "", "html.parser")
    return _escape_quick_actions(_convert(soup, upload_asset, mention, project_url).strip())


def _convert(soup, upload_asset=None, mention=None, project_url=""):
    _normalize(soup)
    for element in soup.find_all("mention-component"):
        user_id = element.get("entity_identifier")
        element.replace_with((mention(user_id) if mention and user_id else None) or "someone")
    for image in soup.find_all("image-component"):
        source = image.get("src") or ""
        if not source.startswith(("http://", "https://")):
            source = upload_asset(source) if upload_asset and source else None
        if source:
            image.replace_with(soup.new_tag("img", src=source, alt=image.get("alt") or "image"))
        else:
            image.decompose()
    for element, attribute in [(link, "href") for link in soup.find_all("a")] + [
        (image, "src") for image in soup.find_all("img")
    ]:
        path = (element.get(attribute) or "").removeprefix(project_url)
        if project_url and UPLOAD_PATH.fullmatch(path):
            element[attribute] = path
    return _Converter(heading_style="ATX", bullets="-", escape_underscores=False).convert_soup(soup)


def _content_of(html, project_url="", is_gitlabs=False):
    """
    The Markdown of each block, without what the editor drops on its own: two texts with the same say the same.
    is_gitlabs is for HTML straight from GitLab's Markdown. What Beehive has no place for is left out of it.
    """
    soup = BeautifulSoup(html or "", "html.parser")
    for link in soup.find_all("a"):
        del link["title"]
    if is_gitlabs:
        for image in soup.find_all("img"):
            # Work items imported before images had one do not have it either
            del image["alt"]
            _drop_size(image)
    # A line break of the text is a <br> in the editor
    for text in soup.find_all(string=lambda value: "\n" in value):
        if text.find_parent(["pre", "code"]) or not text.strip():
            continue
        lines = text.split("\n")
        if text.previous_sibling is not None and text.previous_sibling.name == "br" and not lines[0].strip():
            lines = lines[1:]
        nodes = [soup.new_string(lines[0])]
        for line in lines[1:]:
            nodes += [soup.new_tag("br"), soup.new_string(line)]
        text.replace_with(*nodes)
    _normalize(soup, lift_all_images=True)
    blocks = []
    for node in list(soup.contents):
        block = BeautifulSoup("", "html.parser")
        block.append(node.extract())
        markdown = _convert(block, lambda asset_id: asset_id, lambda user_id: f"@{user_id}", project_url).strip()
        if markdown:
            blocks.append(markdown)
    return blocks


def is_same_content(html, other):
    """Whether two descriptions of Beehive are the same text to GitLab, however different their HTML is"""
    return html == other or _content_of(html) == _content_of(other)


def _source_blocks(markdown, project_url):
    """(first line, line after the last, contents) of each block of a Markdown text"""
    env, blocks, group, lines = {}, [], [], markdown.split("\n")
    for token in _markdown.parse(markdown, env):
        group.append(token)
        if token.level == 0 and token.nesting <= 0:
            html = _markdown.renderer.render(group, _markdown.options, env)
            start, end = group[0].map
            while end > start + 1 and not lines[end - 1].strip():
                end -= 1
            blocks.append((start, end, _content_of(html, project_url, is_gitlabs=True)))
            group = []
    return blocks


def keep_source(source, markdown, project_url=""):
    """
    The Markdown of an edited text, with the blocks nobody edited as they were written in GitLab. Beehive knows no raw
    HTML, for example, and writes lists and tables in its own way.
    """
    source, markdown = (source or "").replace("\r\n", "\n"), markdown or ""
    old_lines, new_lines = source.split("\n"), markdown.split("\n")
    old, new = _source_blocks(source, project_url), _source_blocks(markdown, project_url)
    # One block of GitLab can be several in Beehive, when there is an image in it
    old_contents = [(content, index) for index, block in enumerate(old) for content in block[2]]
    new_contents = [(content, index) for index, block in enumerate(new) for content in block[2]]
    matcher = SequenceMatcher(None, [content for content, _ in old_contents], [content for content, _ in new_contents])
    counterparts = {}
    for old_at, new_at, size in matcher.get_matching_blocks():
        for offset in range(size):
            counterparts[old_contents[old_at + offset][1], old_at + offset] = new_contents[new_at + offset][1]

    # {the first new block: (the old block in its place, the last new block)}
    kept, position = {}, 0
    for index, (start, end, contents) in enumerate(old):
        found = [counterparts.get((index, at)) for at in range(position, position + len(contents))]
        position += len(contents)
        # GitLab would run a command in it as the token's user
        if not found or None in found or QUICK_ACTION.search("\n".join(old_lines[start:end])):
            continue
        covered = range(found[0], found[-1] + 1)
        if sum(len(new[at][2]) for at in covered) == len(contents):
            kept[found[0]] = (index, found[-1])

    # What is between the blocks: empty lines, and the addresses of links like [this][1]
    starts, ends = [start for start, *_ in old], [end for _, end, _ in old]
    between = [old_lines[slice(*lines)] for lines in zip([0, *ends], [*starts, len(old_lines)])]
    result, previous, at = "", None, 0
    while at < len(new):
        index, last = kept.get(at, (None, at))
        start, end, _ = new[at] if index is None else old[index]
        if index is not None and index - 1 == previous:
            # As close to each other as they were
            result += "\n".join(["", *between[index], ""])
            between[index] = []
        elif result:
            result += "\n\n"
        result += "\n".join((new_lines if index is None else old_lines)[start:end])
        previous, at = index, last + 1
    for lines in between:
        addresses = "\n".join(lines).strip()
        if addresses and not QUICK_ACTION.search(addresses):
            result += f"\n\n{addresses}"
    # Blocks can mean something else next to each other
    kept_content, content = (_content_of(_markdown.render(text), project_url, True) for text in (result, markdown))
    return result if kept_content == content else markdown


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
        _drop_size(image)
        upload = upload_of(image.get("src"))
        asset_id = import_upload(upload["secret"], unquote(upload["name"])) if upload and import_upload else None
        if asset_id:
            component = soup.new_tag("image-component", id=str(asset_id), src=str(asset_id))
            if image.get("alt"):
                component["alt"] = image["alt"]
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
