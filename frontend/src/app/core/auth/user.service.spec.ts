import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { UserService } from './user.service';
import { AuthMeResponse } from './auth.models';

// Unsigned JWT-shaped string: only the `exp` claim is read client-side.
function fakeJwt(expSeconds: number): string {
  const payload = btoa(JSON.stringify({ exp: expSeconds }))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
  return `header.${payload}.signature`;
}

const nowSeconds = () => Math.floor(Date.now() / 1000);

function authMe(accessToken: string, idToken = fakeJwt(nowSeconds() + 3600)): AuthMeResponse[] {
  return [
    {
      access_token: accessToken,
      expires_on: new Date(Date.now() + 3_600_000).toISOString(),
      id_token: idToken,
      provider_name: 'aad',
      user_claims: [{ typ: 'name', val: 'Jane Doe' }],
      user_id: 'jane@example.com',
    },
  ];
}

describe('UserService', () => {
  let service: UserService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(UserService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  async function loadUserWith(response: AuthMeResponse[]): Promise<void> {
    const loading = service.loadUser();
    httpMock.expectOne('/.auth/me').flush(response);
    await loading;
  }

  it('uses the Easy Auth access token without calling the backend login', async () => {
    const token = fakeJwt(nowSeconds() + 3600);
    await loadUserWith(authMe(token));

    httpMock.expectNone('/api/v0/auth/login/microsoft');
    expect(service.user()?.name).toBe('Jane Doe');
    expect(await service.getValidAccessToken()).toBe(token);
  });

  it('returns null when no user is signed in', async () => {
    await loadUserWith([]);

    expect(service.isAuthenticated()).toBe(false);
    expect(await service.getValidAccessToken()).toBeNull();
  });

  it('refreshes the Easy Auth store when the access token is about to expire', async () => {
    const fresh = fakeJwt(nowSeconds() + 3600);
    await loadUserWith(authMe(fakeJwt(nowSeconds() + 10)));

    const pending = service.getValidAccessToken();
    httpMock.expectOne('/.auth/refresh').flush('');
    await Promise.resolve();
    httpMock.expectOne('/.auth/me').flush(authMe(fresh));

    expect(await pending).toBe(fresh);
  });

  it('shares a single Easy Auth refresh between concurrent callers', async () => {
    const fresh = fakeJwt(nowSeconds() + 3600);
    await loadUserWith(authMe(fakeJwt(nowSeconds() + 3600)));

    const first = service.refreshAccessToken();
    const second = service.refreshAccessToken();
    httpMock.expectOne('/.auth/refresh').flush('');
    await Promise.resolve();
    httpMock.expectOne('/.auth/me').flush(authMe(fresh));

    expect(await first).toBe(fresh);
    expect(await second).toBe(fresh);
  });

  it('drops the tokens when the Easy Auth refresh fails', async () => {
    await loadUserWith(authMe(fakeJwt(nowSeconds() + 3600)));

    const pending = service.refreshAccessToken();
    httpMock.expectOne('/.auth/refresh').flush('', { status: 401, statusText: 'Unauthorized' });

    expect(await pending).toBeNull();
    expect(await service.getValidAccessToken()).toBeNull();
  });
});
