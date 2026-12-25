/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
import { Navigate } from "react-router";
// helpers
import { withNextPath } from "@/helpers/authentication.helper";
// hooks
import { useInstance } from "@/hooks/store/use-instance";

/**
 * For the pages that create an account or set a password in Beehive. When the company directory
 * holds the passwords they make no sense, so they lead to the sign-in page.
 */
export const LocalPasswordWrapper = observer(function LocalPasswordWrapper({ children }: { children: ReactNode }) {
  const { config } = useInstance();

  if (config?.is_ldap_enabled) return <Navigate to={withNextPath("/")} replace />;
  return <>{children}</>;
});
