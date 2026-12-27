import { type NextRequest } from 'next/server';
import { NextResponse } from 'next/server';

export function middleware(request: NextRequest) {
  const token = request.headers.get('x-api-key');

  // Skip auth for public routes
  if (
    request.nextUrl.pathname.startsWith('/_next') ||
    request.nextUrl.pathname.startsWith('/api/vault') ||
    request.nextUrl.pathname.startsWith('/api/activity') ||
    request.nextUrl.pathname.startsWith('/api/stats')
  ) {
    return NextResponse.next();
  }

  // Simple auth check (can be enhanced with session cookies)
  if (token) {
    return NextResponse.next();
  }

  // For now, allow all requests (can add auth later)
  return NextResponse.next();
}

export const config = {
  matcher: [
    /*
     * Match all request paths except for the ones starting with:
     * - api (API routes)
     * - _next/static (static files)
     * - _next/image (image optimization)
     * - favicon.ico (favicon file)
     */
    '/((?!api/|_next/static|_next/image|favicon.ico).*)',
  ],
};
