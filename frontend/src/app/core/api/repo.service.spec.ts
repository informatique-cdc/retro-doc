import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Observable } from 'rxjs';
import { RepoService } from './repo.service';
import { AnalyzeGitResult } from './api.models';

describe('RepoService', () => {
  let service: RepoService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(RepoService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it.each<[string, (s: RepoService) => Observable<unknown>, string]>([
    ['getRepo', (s) => s.getRepo('a/b'), '/api/v0/repos/a%2Fb'],
    ['getPipelineStatus', (s) => s.getPipelineStatus('r'), '/api/v0/repos/r/pipeline'],
    ['getFileGraphs', (s) => s.getFileGraphs('r', 'f'), '/api/v0/repos/r/files/f/graphs'],
    ['getFileSource', (s) => s.getFileSource('r', 'f'), '/api/v0/repos/r/files/f/src'],
    ['getFileDoc', (s) => s.getFileDoc('r', 'f'), '/api/v0/repos/r/files/f/doc'],
  ])('%s reads its endpoint and returns the body as is', (_, call, url) => {
    let body: unknown;
    call(service).subscribe((res) => (body = res));

    const req = httpMock.expectOne(url);
    expect(req.request.method).toBe('GET');
    req.flush({ ok: true });
    expect(body).toEqual({ ok: true });
  });

  it('unwraps the supported languages', () => {
    let languages: string[] | undefined;
    service.getSupportedLanguages().subscribe((res) => (languages = res));

    httpMock.expectOne('/api/v0/languages').flush({ languages: ['java'] });
    expect(languages).toEqual(['java']);
  });

  it('only sends a search term when there is one', () => {
    service.getRepos().subscribe();
    service.getRepos('foo').subscribe();

    const [all, searched] = httpMock.match((r) => r.url === '/api/v0/repos');
    expect(all.request.params.has('search')).toBe(false);
    expect(searched.request.params.get('search')).toBe('foo');
    all.flush({ repos: [] });
    searched.flush({ repos: [] });
  });

  it('unwraps the file list', () => {
    let files: unknown;
    service.getRepoFiles('r').subscribe((res) => (files = res));

    httpMock.expectOne('/api/v0/repos/r/files').flush({ files: [{ file_id: 'f', path: 'a' }] });
    expect(files).toEqual([{ file_id: 'f', path: 'a' }]);
  });

  it('uploads a zip with one entry per language', () => {
    service
      .analyzeFile(new File(['zip'], 'repo.zip'), 'Repo', ['java', 'cobol'], '#fff')
      .subscribe();

    const req = httpMock.expectOne('/api/v0/repos');
    const body = req.request.body as FormData;
    expect(req.request.method).toBe('POST');
    expect(body.get('file')).toBeInstanceOf(File);
    expect(body.get('name')).toBe('Repo');
    expect(body.getAll('languages')).toEqual(['java', 'cobol']);
    expect(body.get('color')).toBe('#fff');
    req.flush({ repo_id: 'r', status: 'pending' });
  });

  it('joins a shared repository', () => {
    service.importRepo('r').subscribe();

    const req = httpMock.expectOne('/api/v0/repos/r/join');
    expect(req.request.method).toBe('POST');
    req.flush({ repo_id: 'r', name: 'Repo' });
  });

  it('sends a relaunch token only when one is given', () => {
    service.relaunchRepo('r').subscribe();
    service.relaunchRepo('r', 'secret').subscribe();

    const [bare, withToken] = httpMock.match('/api/v0/repos/r/relaunch');
    expect(bare.request.body).toEqual({});
    expect(withToken.request.body).toEqual({ token: 'secret' });
    bare.flush({});
    withToken.flush({});
  });

  it('patches, renews and deletes a repository', () => {
    service.updateUserRepo('r', { name: 'New' }).subscribe();
    service.renewRepo('r').subscribe();
    service.deleteRepo('r').subscribe();

    const [patch, del] = httpMock.match('/api/v0/repos/r');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ name: 'New' });
    expect(del.request.method).toBe('DELETE');
    const renew = httpMock.expectOne('/api/v0/repos/r/renew');
    expect(renew.request.method).toBe('POST');
    expect(renew.request.body).toBeNull();
    patch.flush({});
    renew.flush(null);
    del.flush(null);
  });

  describe('analyzeGit', () => {
    const request = { repo_url: 'https://git/x', name: 'X', color: '#000' };

    it('leaves out the optional fields that were not filled in', () => {
      service.analyzeGit(request).subscribe();

      const req = httpMock.expectOne('/api/v0/repos');
      expect([...(req.request.body as FormData).keys()]).toEqual(['repo_url', 'name', 'color']);
      req.flush({ repo_id: 'r', status: 'pending' });
    });

    it('sends branch, commit and token when given', () => {
      service.analyzeGit({ ...request, branch: 'main', commit: 'abc1234', token: 't' }).subscribe();

      const req = httpMock.expectOne('/api/v0/repos');
      const body = req.request.body as FormData;
      expect([body.get('branch'), body.get('commit'), body.get('token')]).toEqual([
        'main',
        'abc1234',
        't',
      ]);
      req.flush({ repo_id: 'r', status: 'pending' });
    });

    it.each([
      [200, true],
      [202, false],
    ])('reports a %s answer as joined: %s', (status, joined) => {
      let result: AnalyzeGitResult | undefined;
      service.analyzeGit(request).subscribe((res) => (result = res));

      httpMock
        .expectOne('/api/v0/repos')
        .flush({ repo_id: 'r', status: 'pending' }, { status, statusText: 'OK' });
      expect(result).toEqual({ repo_id: 'r', status: 'pending', joined });
    });
  });
});
