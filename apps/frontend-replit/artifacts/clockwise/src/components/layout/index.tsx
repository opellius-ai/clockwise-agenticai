import { ReactNode } from "react";
import { Header } from "./header";
import { Footer } from "./footer";
import { ConciergeWidget } from "./concierge-widget";

export function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen flex flex-col font-sans">
      <Header />
      <main className="flex-1">
        {children}
      </main>
      <Footer />
      <ConciergeWidget />
    </div>
  );
}
