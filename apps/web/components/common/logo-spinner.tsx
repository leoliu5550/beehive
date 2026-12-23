/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { BeehiveLogo } from "@plane/blocks/icons";

export function LogoSpinner() {
  return (
    <div className="flex items-center justify-center">
      <BeehiveLogo
        variant="mark"
        className="h-6 w-auto animate-pulse text-primary motion-reduce:animate-none sm:h-11"
      />
    </div>
  );
}
