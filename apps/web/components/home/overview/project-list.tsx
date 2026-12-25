/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
// plane imports
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { useTranslation } from "@plane/i18n";
import type { TProjectItemsKind, TProjectOverview } from "@plane/types";
// components
import type { TOpenedProjectItems } from "@/components/planning/projects/values";
import { ItemsCount } from "@/components/planning/projects/values";

type Props = {
  workspaceSlug: string;
  projects: TProjectOverview[];
  /** The numbers to show, in this order. */
  kinds: TProjectItemsKind[];
  onOpenItems: (opened: TOpenedProjectItems) => void;
};

/** Projects with some of their numbers, each of which opens the work items it counts. */
export function HomeProjectList(props: Props) {
  const { workspaceSlug, projects, kinds, onOpenItems } = props;
  // plane hooks
  const { t } = useTranslation();

  const renderName = (project: TProjectOverview) => {
    const content = (
      <>
        <span className="grid size-5 shrink-0 place-items-center" aria-hidden>
          <Logo logo={project.logo_props} size={16} />
        </span>
        <span className="truncate">{project.name}</span>
      </>
    );
    const className = "flex min-w-0 grow basis-60 items-center gap-2 text-body-sm-medium text-primary";
    if (!project.is_member)
      return (
        <span className={className} title={project.name}>
          {content}
        </span>
      );
    return (
      <span className={className}>
        <Link
          href={`/${workspaceSlug}/projects/${project.id}/issues`}
          title={project.name}
          className="flex min-w-0 items-center gap-2 rounded-sm outline-none hover:underline focus-visible:ring-2 focus-visible:ring-accent-strong"
        >
          {content}
        </Link>
      </span>
    );
  };

  return (
    <ul className="flex flex-col divide-y divide-subtle-1">
      {projects.map((project) => (
        <li key={project.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-2 py-2">
          {renderName(project)}
          <dl className="flex flex-wrap items-center gap-x-5 gap-y-1 text-body-xs-regular">
            {kinds.map((kind) => (
              <div key={kind} className="flex items-center gap-2">
                <dt className="text-tertiary">{t(`planning.projects.${kind}`)}</dt>
                <dd className="text-body-sm-medium text-primary">
                  <ItemsCount project={project} kind={kind} onOpen={onOpenItems} />
                </dd>
              </div>
            ))}
          </dl>
        </li>
      ))}
    </ul>
  );
}
