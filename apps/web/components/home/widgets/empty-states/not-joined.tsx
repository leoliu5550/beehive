/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
// components
import { useIsInNoProject, useNoJoinedProjects } from "@/components/project/no-joined-projects";

/** Tells on the home page that one is in no project. */
export const NoJoinedProjectsNotice = observer(function NoJoinedProjectsNotice() {
  // hooks
  const isInNoProject = useIsInNoProject();
  // without the button to create a project, which the first steps below offer
  const { title, description, overviewAction } = useNoJoinedProjects();

  if (!isInNoProject) return null;
  return (
    <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-subtle bg-layer-2 p-4">
      <div className="flex min-w-0 flex-col gap-1">
        <h3 className="text-body-sm-semibold text-primary">{title}</h3>
        <p className="text-body-xs-regular text-secondary">{description}</p>
      </div>
      {overviewAction && (
        <Button
          variant="secondary"
          size="md"
          stretch="auto"
          label={overviewAction.label}
          onClick={overviewAction.onClick}
        />
      )}
    </section>
  );
});
