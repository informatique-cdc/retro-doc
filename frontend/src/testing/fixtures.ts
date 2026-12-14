import { Repo } from '../app/core/api';

const DATE = '2026-01-01T00:00:00Z';

/** A zip-uploaded repository; pass only the fields a test is about. */
export function aRepo(overrides: Partial<Repo> = {}): Repo {
  return {
    repo_id: 'repo-1',
    name: 'Billing',
    repo_url: '',
    repo_hash: null,
    languages: ['java'],
    analyzer_version: '1.0.0',
    stale: false,
    color: null,
    created_at: DATE,
    updated_at: DATE,
    added_at: DATE,
    expires_at: null,
    ...overrides,
  };
}
