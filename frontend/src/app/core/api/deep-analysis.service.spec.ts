import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { DeepAnalysisService } from './deep-analysis.service';
import { DeepAnalysis } from './api.models';

describe('DeepAnalysisService', () => {
  let service: DeepAnalysisService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(DeepAnalysisService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('starts an analysis of a repository', () => {
    service.createAnalysis('repo-1', 'Why?').subscribe();

    const req = httpMock.expectOne('/api/v0/deep-analysis');
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ repo_id: 'repo-1', query: 'Why?' });
    req.flush({});
  });

  it('lists the analyses of one repository, or of all', () => {
    let listed: DeepAnalysis[] | undefined;
    service.listAnalyses('repo-1').subscribe((res) => (listed = res));
    service.listAnalyses().subscribe();

    const [scoped, all] = httpMock.match((r) => r.url === '/api/v0/deep-analysis');
    expect(scoped.request.params.get('repo_id')).toBe('repo-1');
    expect(all.request.params.has('repo_id')).toBe(false);
    scoped.flush({ analyses: [{ id: 'da-1' }] });
    all.flush({ analyses: [] });
    expect(listed).toEqual([{ id: 'da-1' }]);
  });

  it('reads and deletes one analysis by its encoded id', () => {
    service.getAnalysis('a/b').subscribe();
    service.deleteAnalysis('a/b').subscribe();

    const [read, del] = httpMock.match('/api/v0/deep-analysis/a%2Fb');
    expect(read.request.method).toBe('GET');
    expect(del.request.method).toBe('DELETE');
    read.flush({});
    del.flush(null);
  });

  it('downloads the report as a named PDF', () => {
    // jsdom has neither object URLs nor navigation, so both are stood in for.
    URL.createObjectURL = vi.fn(() => 'blob:report');
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      expect(this.download).toBe('deep-analysis-da-1.pdf');
      expect(this.href).toBe('blob:report');
    });

    service.downloadPdf('da-1');
    const req = httpMock.expectOne('/api/v0/deep-analysis/da-1/pdf');
    expect(req.request.responseType).toBe('blob');
    req.flush(new Blob(['%PDF']));

    expect(click).toHaveBeenCalled();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:report');
    click.mockRestore();
  });
});
