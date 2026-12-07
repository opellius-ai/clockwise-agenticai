import type { ReactNode } from "react";
import { Link, useLocation } from "wouter";

export function GateAwareLink({
  href,
  className,
  children,
}: {
  href: string;
  className?: string;
  children: ReactNode;
}) {
  const [location] = useLocation();

  // Leaving the public showcase must make a real HTTP request so nginx can
  // enforce the application access gate. Client-side routing would bypass
  // that page-level check and only fail later when the private page calls an
  // API endpoint.
  if (location === "/showcase" && href !== "/showcase") {
    return <a href={href} className={className}>{children}</a>;
  }

  return <Link href={href} className={className}>{children}</Link>;
}
