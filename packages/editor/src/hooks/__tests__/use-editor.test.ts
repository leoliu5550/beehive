/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Editor } from "@tiptap/core";
import { EditorContent } from "@tiptap/react";
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import type { Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SideMenuExtension } from "@/extensions";
import { TrailingNode } from "@/extensions/trailing-node";
import type { TEditorHookProps } from "@/types";
import { useEditor } from "../use-editor";

// Its CommonJS build is loaded here, along with a second copy of ProseMirror that an editor cannot work with
vi.mock("prosemirror-codemark", () => ({ default: () => [] }));

const DOCUMENTS = {
  text: "<p>Hello <strong>bold</strong> 🙂 https://example.com </p>",
  tasks: '<ul data-type="taskList"><li data-type="taskItem" data-checked="false">todo</li></ul>',
  lists: "<ol><li>one</li></ol><ol><li>two<ul><li>nested</li></ul></li></ol>",
  table: "<table><thead><tr><th>a</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>",
  code: '<pre><code class="language-python">print(1)</code></pre>',
  rule: "<h1>Title</h1><blockquote><p>quoted</p></blockquote><hr>",
  image: '<p>see</p><image-component src="an-asset"></image-component>',
};

let root: Root;
let editor: Editor | null;
const onChange = vi.fn();

function TestEditor({ initialValue }: { initialValue: string }) {
  editor = useEditor({
    disabledExtensions: [],
    editable: true,
    enableHistory: true,
    extendedEditorProps: {},
    extensions: [SideMenuExtension({ aiEnabled: false, dragDropEnabled: true }), TrailingNode],
    fileHandler: { assetsUploadStatus: {}, validation: { maxFileSize: 1 } },
    flaggedExtensions: [],
    getEditorMetaData: () => ({ file_assets: [], user_mentions: [] }),
    initialValue,
    mentionHandler: { renderComponent: () => null, getMentionedEntityDetails: () => undefined },
    onChange,
  } as unknown as TEditorHookProps);
  return createElement(EditorContent, { editor });
}

const open = async (initialValue: string): Promise<Editor> => {
  await act(() => root.render(createElement(TestEditor, { initialValue })));
  await act(async () => {
    // tiptap reports the creation of an editor in a timeout
    await new Promise((resolve) => {
      setTimeout(resolve, 20);
    });
  });
  if (!editor) throw new Error("The editor was not created");
  return editor;
};

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  onChange.mockClear();
  root = createRoot(document.createElement("div"));
});

afterEach(() => {
  act(() => root.unmount());
  vi.unstubAllGlobals();
});

describe("onChange", () => {
  it.each(Object.entries(DOCUMENTS))("is not called for opening a document with %s", async (_, html) => {
    const opened = await open(html);
    // The document did change, or this would prove nothing
    expect(opened.getHTML()).toContain("data-id");
    opened.commands.setTextSelection(1);
    opened.commands.updateAssetsUploadStatus?.({});
    expect(onChange).not.toHaveBeenCalled();
  });

  it("is not called for what a plugin adds without an edit", async () => {
    const opened = await open("<h1></h1>");
    opened.commands.setTextSelection(1);
    // An empty paragraph after the title
    expect(opened.state.doc.childCount).toBe(2);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("is called for an edit, with the normalization that came before it", async () => {
    const opened = await open(DOCUMENTS.text);
    opened.commands.insertContentAt(1, "Oh. ");
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][1]).toMatch(/data-id="[^"]+".*Oh\. Hello/);
    opened.commands.undo();
    expect(onChange).toHaveBeenCalledTimes(2);
    expect(opened.getText()).toMatch(/^Hello/);
  });

  it("is called for ticking a task", async () => {
    const opened = await open(DOCUMENTS.tasks);
    opened.chain().setTextSelection(3).updateAttributes("taskItem", { checked: true }).run();
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][1]).toContain('data-checked="true"');
  });

  it("is called for a change made through the ref, such as restoring a version", async () => {
    const opened = await open(DOCUMENTS.text);
    opened.commands.setContent("<p>older</p>", { emitUpdate: true });
    expect(onChange).toHaveBeenCalledTimes(1);
  });
});
