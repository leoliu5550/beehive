/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { SITE_SHORT_NAME, WEBSITE_URL } from "@plane/constants";
import { SourceCodeTextLink } from "@plane/blocks/common";
// assets
import { BeehiveLogo } from "@plane/blocks/icons";

type TPoweredBy = {
  disabled?: boolean;
};

export function PoweredBy(props: TPoweredBy) {
  // props
  const { disabled = false } = props;

  return (
    <div className="fixed right-5 bottom-2.5 !z-[999999] flex items-center gap-2 rounded-sm border border-subtle bg-layer-3 px-2 py-1 text-caption-sm-regular shadow-raised-100">
      {!disabled && WEBSITE_URL && (
        <a href={WEBSITE_URL} className="flex items-center gap-1" target="_blank" rel="noreferrer noopener">
          <BeehiveLogo variant="mark" className="h-3 w-auto text-primary" aria-hidden />
          <div>
            Powered by <span className="font-semibold">{SITE_SHORT_NAME}</span>
          </div>
        </a>
      )}
      <SourceCodeTextLink />
    </div>
  );
}
