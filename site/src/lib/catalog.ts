// Written by scripts/build_docs.py on every build. Never edit by hand.
import catalog from '../generated/catalog.json';

export type Skill = (typeof catalog.skills)[number];
export type Instruction = (typeof catalog.instructions)[number];
export type Hook = (typeof catalog.hooks)[number];
export type Workflow = (typeof catalog.workflows)[number];

/** Prefix a site path with the configured base (e.g. /noodle-bowl). */
export const url = (path: string) => import.meta.env.BASE_URL.replace(/\/$/, '') + path;

export default catalog;
