/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export function MindMapLayoutLoader() {
  return (
    <div className="flex h-full w-full animate-pulse items-center justify-center bg-surface-1 p-8">
      <div className="flex items-center gap-16">
        <div className="h-14 w-52 rounded-lg border border-subtle bg-layer-1" />
        <div className="flex flex-col gap-6">
          <div className="flex items-center gap-14">
            <div className="h-12 w-56 rounded-lg border border-subtle bg-layer-1" />
            <div className="flex flex-col gap-3">
              <div className="h-14 w-60 rounded-lg border border-subtle bg-layer-1" />
              <div className="h-14 w-60 rounded-lg border border-subtle bg-layer-1" />
            </div>
          </div>
          <div className="flex items-center gap-14">
            <div className="h-12 w-56 rounded-lg border border-subtle bg-layer-1" />
            <div className="h-14 w-60 rounded-lg border border-subtle bg-layer-1" />
          </div>
        </div>
      </div>
    </div>
  );
}
