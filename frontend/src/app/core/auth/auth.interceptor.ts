import { HttpErrorResponse, HttpInterceptorFn, HttpRequest } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, from, switchMap, throwError } from 'rxjs';
import { UserService } from './user.service';

function withBearer(req: HttpRequest<unknown>, token: string | null): HttpRequest<unknown> {
  return token ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;
}

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const userService = inject(UserService);

  // Only backend API calls carry the Easy Auth access token. Skip Easy Auth
  // itself (/.auth/me, /.auth/refresh) and static assets.
  if (!req.url.startsWith('/api/')) {
    return next(req);
  }

  return from(userService.getValidAccessToken()).pipe(
    switchMap((token) =>
      next(withBearer(req, token)).pipe(
        catchError((error) => {
          if (error instanceof HttpErrorResponse && error.status === 401) {
            return from(userService.refreshAccessToken()).pipe(
              switchMap((refreshed) =>
                refreshed ? next(withBearer(req, refreshed)) : throwError(() => error),
              ),
            );
          }
          return throwError(() => error);
        }),
      ),
    ),
  );
};
