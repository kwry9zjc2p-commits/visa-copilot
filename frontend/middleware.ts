import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { jwtVerify } from "jose/jwt/verify";
const secret = new TextEncoder().encode(process.env.JWT_SECRET || "change_me");
if(process.env.NODE_ENV==="production" && !process.env.JWT_SECRET){ throw new Error("JWT_SECRET must be set in production"); }
export async function middleware(req: NextRequest) {
  const token = req.cookies.get("vc_token")?.value;
  const isAdminPage = req.nextUrl.pathname.startsWith("/admin");
  const isAuthPage = req.nextUrl.pathname.startsWith("/login");
  if (!token && !isAuthPage) {
    return NextResponse.redirect(new URL("/login", req.url));
  }
  if (token && isAuthPage) {
    return NextResponse.redirect(new URL("/", req.url));
  }
  if (isAdminPage && token) {
    try {
      // Display guard only: the API checks the role on every admin request.
      const { payload } = await jwtVerify(token, secret, {
        algorithms: ["HS256", "HS384", "HS512"],
        issuer: process.env.JWT_ISSUER || "copilote-pme",
        audience: "copilote-pme-api",
      });
      if (payload.type !== "access") throw new Error("wrong token type");
      if (!payload.is_admin) {
        return NextResponse.redirect(new URL("/", req.url));
      }
    } catch {
      return NextResponse.redirect(new URL("/login", req.url));
    }
  }
  return NextResponse.next();
}
export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
