/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Avatar } from "@makeplane/propel/components/avatar";
import { getFileURL } from "@plane/utils";

export type TListedPerson = {
  key: string;
  name: string;
  email?: string | null;
  avatarUrl?: string | null;
  /** What else to say about this person, one fact each. */
  notes?: string[];
};

type Props = {
  people: TListedPerson[];
  /** Shown when there is nobody. */
  empty: string;
};

/** People with their mail addresses. */
export function PeopleList(props: Props) {
  const { people, empty } = props;

  if (people.length === 0) return <p className="text-body-sm-regular text-tertiary">{empty}</p>;
  return (
    <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
      {people.map(({ key, name, email, avatarUrl, notes }) => (
        <li key={key} className="flex gap-3 px-3 py-2">
          <span className="shrink-0" aria-hidden>
            <Avatar size="sm" alt={name} src={getFileURL(avatarUrl ?? "")} />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <p className="flex flex-wrap gap-x-2 text-body-sm-regular text-primary">
              <span className="break-words">{name}</span>
              {email && <span className="break-all text-tertiary">{email}</span>}
            </p>
            {notes?.map((note) => (
              <p key={note} className="text-body-xs-regular text-secondary">
                {note}
              </p>
            ))}
          </div>
        </li>
      ))}
    </ul>
  );
}
