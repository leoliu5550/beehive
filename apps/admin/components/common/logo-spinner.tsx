/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { BeehiveLogo } from "@plane/blocks/brand";

export function LogoSpinner() {
  return (
    <div className="flex items-center justify-center">
      <BeehiveLogo variant="mark" className="h-10 animate-beehive-hover motion-reduce:animate-none sm:h-14" />
    </div>
  );
}
