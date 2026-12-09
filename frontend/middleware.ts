import { NextResponse, type NextRequest } from "next/server";

export function middleware(request: NextRequest) {
  if (process.env.NODE_ENV !== "development" || request.nextUrl.protocol !== "https:") {
    return NextResponse.next();
  }

  // The external API rewrite forwards the host but omits the HTTPS scheme.
  const headers = new Headers(request.headers);
  headers.set("x-forwarded-proto", "https");
  return NextResponse.next({ request: { headers } });
}

export const config = {
  matcher: ["/api/auth/google/callback", "/api/auth/email/callback"],
};
