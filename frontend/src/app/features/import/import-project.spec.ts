import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { ActivatedRoute, Router, convertToParamMap } from '@angular/router';
import { Observable, of, throwError } from 'rxjs';
import { ImportProject } from './import-project';
import { ImportRepoResponse, RepoService } from '../../core/api';

interface ImportProjectInternals {
  state(): 'loading' | 'error';
  goToDashboard(): void;
}

describe('ImportProject', () => {
  let router: { navigate: ReturnType<typeof vi.fn> };

  function setup(
    query: Record<string, string>,
    importRepo: () => Observable<ImportRepoResponse> = () => of({ repo_id: 'mine', name: 'Repo' }),
  ): ImportProjectInternals {
    router = { navigate: vi.fn() };
    TestBed.configureTestingModule({
      providers: [
        { provide: RepoService, useValue: { importRepo } },
        { provide: Router, useValue: router },
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { queryParamMap: convertToParamMap(query) } },
        },
      ],
    });
    TestBed.overrideComponent(ImportProject, { set: { template: '' } });

    const fixture = TestBed.createComponent(ImportProject);
    fixture.detectChanges();
    return fixture.componentInstance as unknown as ImportProjectInternals;
  }

  it('fails without a repository to import', () => {
    expect(setup({}).state()).toBe('error');
  });

  it('opens the imported repository', () => {
    setup({ repo: 'shared' });

    expect(router.navigate).toHaveBeenCalledWith(['/project', 'mine']);
  });

  it('opens the repository the user already has', () => {
    setup({ repo: 'shared' }, () => throwError(() => new HttpErrorResponse({ status: 409 })));

    expect(router.navigate).toHaveBeenCalledWith(['/project', 'shared']);
  });

  it('fails on any other error and offers the way back', () => {
    const component = setup({ repo: 'shared' }, () =>
      throwError(() => new HttpErrorResponse({ status: 500 })),
    );
    expect(component.state()).toBe('error');

    component.goToDashboard();
    expect(router.navigate).toHaveBeenCalledWith(['/']);
  });
});
