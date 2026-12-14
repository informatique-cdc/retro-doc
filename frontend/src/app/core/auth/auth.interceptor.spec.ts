import { TestBed } from '@angular/core/testing';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { authInterceptor } from './auth.interceptor';
import { UserService } from './user.service';

describe('authInterceptor', () => {
  let http: HttpClient;
  let httpMock: HttpTestingController;
  let userService: {
    getValidAccessToken: ReturnType<typeof vi.fn>;
    refreshAccessToken: ReturnType<typeof vi.fn>;
  };

  beforeEach(() => {
    userService = {
      getValidAccessToken: vi.fn().mockResolvedValue('api-token'),
      refreshAccessToken: vi.fn().mockResolvedValue('refreshed-token'),
    };
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        { provide: UserService, useValue: userService },
      ],
    });
    http = TestBed.inject(HttpClient);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  // The interceptor awaits the token promise before sending the request.
  const flushPromises = () => new Promise((resolve) => setTimeout(resolve));

  it('sends the Easy Auth access token to the backend API', async () => {
    http.get('/api/v0/repos').subscribe();
    await flushPromises();

    const req = httpMock.expectOne('/api/v0/repos');
    expect(req.request.headers.get('Authorization')).toBe('Bearer api-token');
    req.flush([]);
  });

  it('does not add a token to Easy Auth endpoints', () => {
    http.get('/.auth/me').subscribe();

    const req = httpMock.expectOne('/.auth/me');
    expect(req.request.headers.has('Authorization')).toBe(false);
    req.flush([]);
  });

  it('refreshes the token and retries once after a 401', async () => {
    let body: unknown;
    http.get('/api/v0/repos').subscribe((res) => (body = res));
    await flushPromises();

    httpMock.expectOne('/api/v0/repos').flush('', { status: 401, statusText: 'Unauthorized' });
    await flushPromises();

    const retry = httpMock.expectOne('/api/v0/repos');
    expect(retry.request.headers.get('Authorization')).toBe('Bearer refreshed-token');
    retry.flush(['repo']);
    expect(userService.refreshAccessToken).toHaveBeenCalledTimes(1);
    expect(body).toEqual(['repo']);
  });

  it('surfaces the 401 when the refresh yields no token', async () => {
    userService.refreshAccessToken.mockResolvedValue(null);
    let status: number | undefined;
    http.get('/api/v0/repos').subscribe({ error: (err) => (status = err.status) });
    await flushPromises();

    httpMock.expectOne('/api/v0/repos').flush('', { status: 401, statusText: 'Unauthorized' });
    await flushPromises();

    httpMock.expectNone('/api/v0/repos');
    expect(status).toBe(401);
  });
});
