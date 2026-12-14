import { TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { of, throwError } from 'rxjs';
import { EditRepoDialog } from './edit-repo-dialog';
import { Repo, RepoService, RepoStore } from '../../../core/api';
import { aRepo } from '../../../../testing/fixtures';

interface EditRepoDialogInternals {
  repoName(): string;
  selectedColor(): string;
  serverError(): string | null;
  loading(): boolean;
  confirmingDelete(): boolean;
  deleting(): boolean;
  languageLabel(): string;
  onNameInput(value: string): void;
  selectColor(color: string): void;
  onSubmit(): void;
  requestDelete(): void;
  cancelDelete(): void;
  confirmDelete(): void;
}

describe('EditRepoDialog', () => {
  let repoService: {
    updateUserRepo: ReturnType<typeof vi.fn>;
    deleteRepo: ReturnType<typeof vi.fn>;
  };
  let repoStore: { invalidateRepos: ReturnType<typeof vi.fn> };
  let events: string[];

  function setup(repo: Repo = aRepo()): EditRepoDialogInternals {
    const fixture = TestBed.createComponent(EditRepoDialog);
    fixture.componentRef.setInput('repo', repo);
    const outputs = fixture.componentInstance;
    outputs.saved.subscribe(() => events.push('saved'));
    outputs.deleted.subscribe(() => events.push('deleted'));
    outputs.closed.subscribe(() => events.push('closed'));
    fixture.detectChanges();
    return fixture.componentInstance as unknown as EditRepoDialogInternals;
  }

  beforeEach(() => {
    repoService = { updateUserRepo: vi.fn(() => of({})), deleteRepo: vi.fn(() => of(undefined)) };
    repoStore = { invalidateRepos: vi.fn() };
    events = [];

    TestBed.configureTestingModule({
      providers: [
        provideTranslateService({}),
        { provide: RepoService, useValue: repoService },
        { provide: RepoStore, useValue: repoStore },
      ],
    });
  });

  it('starts from the repository name and colour', () => {
    const component = setup(aRepo({ color: '#EF4444', languages: ['java', 'cobol'] }));

    expect(component.repoName()).toBe('Billing');
    expect(component.selectedColor()).toBe('#EF4444');
    expect(component.languageLabel()).toBe('Java, COBOL');
  });

  it('falls back to the default colour for a repository without one', () => {
    expect(setup().selectedColor()).toBe('#3B82F6');
  });

  it('saves the trimmed name and the picked colour', () => {
    const component = setup();
    component.onNameInput('  Ledger ');
    component.selectColor('#22C55E');

    component.onSubmit();

    expect(repoService.updateUserRepo).toHaveBeenCalledWith('repo-1', {
      name: 'Ledger',
      color: '#22C55E',
    });
    expect(repoStore.invalidateRepos).toHaveBeenCalled();
    expect(events).toEqual(['closed', 'saved']);
  });

  it('stays open with an error when the save fails', () => {
    repoService.updateUserRepo.mockReturnValue(throwError(() => new Error('offline')));
    const component = setup();

    component.onSubmit();

    expect(component.serverError()).toBe('editRepoDialog.saveFailed');
    expect(component.loading()).toBe(false);
    expect(events).toEqual([]);
  });

  it('asks for confirmation before deleting', () => {
    const component = setup();

    component.requestDelete();
    expect(component.confirmingDelete()).toBe(true);
    component.cancelDelete();
    expect(component.confirmingDelete()).toBe(false);
    expect(repoService.deleteRepo).not.toHaveBeenCalled();
  });

  it('deletes the repository once confirmed', () => {
    const component = setup();

    component.requestDelete();
    component.confirmDelete();

    expect(repoService.deleteRepo).toHaveBeenCalledWith('repo-1');
    expect(events).toEqual(['closed', 'deleted']);
  });

  it('stays open with an error when the delete fails', () => {
    repoService.deleteRepo.mockReturnValue(throwError(() => new Error('offline')));
    const component = setup();

    component.confirmDelete();

    expect(component.serverError()).toBe('editRepoDialog.deleteFailed');
    expect(component.deleting()).toBe(false);
  });
});
