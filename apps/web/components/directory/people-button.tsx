/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";

type Props = {
  /** How many there are. Left out while nobody knows it. */
  count: number | null;
  /** The group or role. The number alone says too little to a screen reader. */
  name: string;
  onClick: () => void;
};

/** A number of people that opens who they are. */
export function PeopleButton(props: Props) {
  const { count, name, onClick } = props;
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const action = t("workspace_settings.settings.directory.people.show");
  const label = count === null ? action : t("workspace_settings.settings.roles.people", { count });

  return (
    <button
      type="button"
      aria-haspopup="dialog"
      aria-label={count === null ? `${action}: ${name}` : `${label}, ${action}: ${name}`}
      className="shrink-0 cursor-pointer rounded-md px-1 py-0.5 text-body-xs-regular text-secondary underline decoration-dotted underline-offset-4 outline-none hover:bg-layer-transparent-hover hover:decoration-solid focus-visible:ring-2 focus-visible:ring-accent-strong"
      onClick={onClick}
    >
      {label}
    </button>
  );
}
