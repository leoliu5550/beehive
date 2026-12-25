/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { useId } from "react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";

type Props = {
  title: string;
  /** Links next to the title. */
  actions?: ReactNode;
  children: ReactNode;
};

/** A part of the home page, with the same heading as the widgets below. */
export function HomeSection(props: Props) {
  const { title, actions, children } = props;
  const titleId = useId();

  return (
    <section aria-labelledby={titleId}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h3 id={titleId} className="text-body-sm-semibold text-tertiary">
          {title}
        </h3>
        {actions && <div className="flex flex-wrap items-center gap-x-4 gap-y-1">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

export function HomeSectionLoader() {
  return (
    <Loader className="flex flex-col gap-2">
      {["a", "b", "c"].map((key) => (
        <Loader.Item key={key} height="36px" />
      ))}
    </Loader>
  );
}

type ErrorProps = {
  title: string;
  error: unknown;
  onRetry: () => void;
};

export function HomeSectionError(props: ErrorProps) {
  const { title, error, onRetry } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <Banner
      placement="inline"
      variant="danger"
      title={title}
      description={getPlanningErrorMessage(error)}
      actions={<Button variant="secondary" size="md" stretch="auto" label={t("common.retry")} onClick={onRetry} />}
    />
  );
}
