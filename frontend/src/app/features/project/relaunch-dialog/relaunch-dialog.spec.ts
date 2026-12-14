import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { provideTranslateService } from '@ngx-translate/core';
import { of, throwError } from 'rxjs';
import { RelaunchDialog, RelaunchReason } from './relaunch-dialog';
import { RelaunchRepoResponse, Repo, RepoService, RepoStore } from '../../../core/api';
import { aRepo } from '../../../../testing/fixtures';

interface RelaunchDialogInternals {
  isGit(): boolean;
  titleKey(): string;
  explanationKey(): string;
  confirmKey(): string;
  pendingKey(): string;
  showKeepsExisting(): boolean;
  serverError(): string | null;
  loading(): boolean;
  onTokenInput(value: string): void;
  onConfirm(): void;
}

describe('RelaunchDialog', () => {
  let repoService: { relaunchRepo: ReturnType<typeof vi.fn> };
  let repoStore: { invalidateRepos: ReturnType<typeof vi.fn> };
  let relaunched: RelaunchRepoResponse[];

  function setup(reason: RelaunchReason = 'stale', repo: Repo = aRepo()): RelaunchDialogInternals {
    const fixture = TestBed.createComponent(RelaunchDialog);
    fixture.componentRef.setInput('repo', repo);
    fixture.componentRef.setInput('reason', reason);
    fixture.componentInstance.relaunched.subscribe((r) => relaunched.push(r));
    fixture.detectChanges();
    return fixture.componentInstance as unknown as RelaunchDialogInternals;
  }

  beforeEach(() => {
    repoService = { relaunchRepo: vi.fn(() => of({ repo_id: 'repo-2', status: 'pending' })) };
    repoStore = { invalidateRepos: vi.fn() };
    relaunched = [];

    TestBed.configureTestingModule({
      providers: [
        provideTranslateService({}),
        { provide: RepoService, useValue: repoService },
        { provide: RepoStore, useValue: repoStore },
      ],
    });
  });

  it.each<[RelaunchReason, string, string, string, string, boolean]>([
    ['failed', 'retryTitle', 'explainFailed', 'retryConfirm', 'relaunching', true],
    ['never', 'startTitle', 'explainNever', 'startConfirm', 'starting', false],
    ['stale', 'title', 'explainStale', 'confirm', 'relaunching', true],
    ['stuck', 'retryTitle', 'explainStuck', 'retryConfirm', 'relaunching', true],
  ])(
    'words a %s relaunch for its reason',
    (reason, title, explanation, confirm, pending, keeps) => {
      const component = setup(reason);

      expect([
        component.titleKey(),
        component.explanationKey(),
        component.confirmKey(),
        component.pendingKey(),
      ]).toEqual([title, explanation, confirm, pending].map((key) => `relaunchDialog.${key}`));
      expect(component.showKeepsExisting()).toBe(keeps);
    },
  );

  it('asks for a token only for a git source', () => {
    expect(setup().isGit()).toBe(false);
    expect(setup('stale', aRepo({ repo_hash: 'abc1234' })).isGit()).toBe(true);
  });

  it('relaunches without a token when none was typed', () => {
    const component = setup();
    component.onTokenInput('   ');

    component.onConfirm();

    expect(repoService.relaunchRepo).toHaveBeenCalledWith('repo-1', undefined);
    expect(repoStore.invalidateRepos).toHaveBeenCalled();
    expect(relaunched).toEqual([{ repo_id: 'repo-2', status: 'pending' }]);
  });

  it('passes the trimmed token along', () => {
    const component = setup('stale', aRepo({ repo_hash: 'abc1234' }));
    component.onTokenInput(' secret ');

    component.onConfirm();

    expect(repoService.relaunchRepo).toHaveBeenCalledWith('repo-1', 'secret');
  });

  it.each([
    [409, 'relaunchDialog.nothingToDo'],
    [422, 'relaunchDialog.unresolved'],
    [502, 'relaunchDialog.unreachable'],
    [500, 'relaunchDialog.failed'],
  ])('explains a %s answer', (status, message) => {
    repoService.relaunchRepo.mockReturnValue(throwError(() => new HttpErrorResponse({ status })));
    const component = setup();

    component.onConfirm();

    expect(component.serverError()).toBe(message);
    expect(component.loading()).toBe(false);
    expect(relaunched).toEqual([]);
  });
});
