import { useLocation } from "wouter";
import { useGetCart } from "@workspace/api-client-react";
import { getSessionId } from "@/lib/session";
import { useLanguage } from "@/lib/i18n/context";
import { ShoppingBag, User, Menu, Sparkles, Search, X } from "lucide-react";
import { useState, useEffect, useRef } from "react";
import { GateAwareLink } from "./gate-aware-link";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
  SheetClose,
} from "@/components/ui/sheet";

export function Header() {
  const [location, setLocation] = useLocation();
  const isPublicShowcase = location === "/showcase";
  const sessionId = getSessionId();
  const { data: cart } = useGetCart(
    { sessionId },
    {
      query: {
        // The public showcase is intentionally static. Do not make a gated
        // API request merely to render its shared header.
        enabled: !isPublicShowcase,
        queryKey: ["cart", sessionId],
      },
    }
  );
  const { t, lang, setLang } = useLanguage();

  const itemCount = cart?.items?.reduce((sum, item) => sum + item.quantity, 0) || 0;

  const [isScrolled, setIsScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (searchOpen) searchInputRef.current?.focus();
  }, [searchOpen]);

  function submitSearch(e: React.FormEvent) {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    const destination = `/collection?search=${encodeURIComponent(q)}`;
    if (isPublicShowcase) {
      window.location.assign(destination);
    } else {
      setLocation(destination);
    }
    setSearchOpen(false);
    setSearchQuery("");
    setMobileOpen(false);
  }

  useEffect(() => {
    const handleScroll = () => {
      setIsScrolled(window.scrollY > 0);
    };
    window.addEventListener("scroll", handleScroll);
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  const navLinks = [
    { href: "/collection", label: t.header.collection },
    { href: "/brands", label: t.header.maisons },
    { href: "/about", label: t.header.heritage },
    { href: "/showcase", label: t.header.aboutProject },
    { href: "/concierge", label: t.header.concierge },
    { href: "/account", label: t.header.account },
  ];

  function LanguageSwitcher({ className = "" }: { className?: string }) {
    return (
      <div className={`flex items-center gap-1.5 text-xs tracking-[0.12em] ${className}`}>
        <button
          type="button"
          onClick={() => setLang("en")}
          aria-current={lang === "en"}
          className={`transition-colors ${lang === "en" ? "text-primary" : "text-foreground/50 hover:text-foreground"}`}
        >
          EN
        </button>
        <span className="text-foreground/30">/</span>
        <button
          type="button"
          onClick={() => setLang("fr")}
          aria-current={lang === "fr"}
          className={`transition-colors ${lang === "fr" ? "text-primary" : "text-foreground/50 hover:text-foreground"}`}
        >
          FR
        </button>
      </div>
    );
  }

  return (
    <header className={`sticky top-0 z-50 w-full h-[4.5rem] bg-background/95 backdrop-blur-sm transition-all duration-300 ${isScrolled ? "border-b border-primary/20" : "border-b border-transparent"}`}>
      <div className="container mx-auto px-4 md:px-8 h-full grid grid-cols-[1fr_auto_1fr] items-center gap-4">
        {/* Left: nav (lg+) / hamburger (below lg) */}
        <div className="flex items-center min-w-0 overflow-hidden">
        {/* Desktop nav */}
        <nav className="hidden lg:flex items-center gap-4 lg:gap-5 xl:gap-6 min-w-0">
          <GateAwareLink href="/collection" className="text-xs tracking-[0.16em] uppercase text-foreground/65 hover:text-foreground transition-colors whitespace-nowrap">
            {t.header.collection}
          </GateAwareLink>
          <GateAwareLink href="/brands" className="text-xs tracking-[0.16em] uppercase text-foreground/65 hover:text-foreground transition-colors whitespace-nowrap">
            {t.header.maisons}
          </GateAwareLink>
          <GateAwareLink href="/about" className="text-xs tracking-[0.16em] uppercase text-foreground/65 hover:text-foreground transition-colors whitespace-nowrap">
            {t.header.heritage}
          </GateAwareLink>
          <GateAwareLink href="/showcase" className="flex items-center gap-1.5 text-xs tracking-[0.16em] uppercase text-primary hover:text-primary/80 transition-colors whitespace-nowrap">
            <Sparkles className="w-3.5 h-3.5 shrink-0" />
            {t.header.aboutProject}
          </GateAwareLink>
        </nav>

        {/* Mobile / tablet hamburger */}
        <div className="lg:hidden">
          <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
            <SheetTrigger aria-label="Open menu" className="text-foreground/70 hover:text-foreground transition-colors">
              <Menu className="w-6 h-6" />
            </SheetTrigger>
            <SheetContent side="left" className="w-72 border-white/10">
              <SheetHeader>
                <SheetTitle className="font-display text-xl tracking-[0.32em] uppercase text-left">
                  Clockwise
                </SheetTitle>
              </SheetHeader>
              <form onSubmit={submitSearch} className="flex items-center gap-2 mt-6 border-b border-white/15 focus-within:border-primary/50 transition-colors">
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder={t.header.searchPlaceholder}
                  className="flex-1 bg-transparent outline-none text-sm font-light py-2 placeholder:text-muted-foreground/40"
                />
                <button type="submit" aria-label={t.header.search} className="text-foreground/60 hover:text-foreground transition-colors shrink-0">
                  <Search className="w-4 h-4" />
                </button>
              </form>
              <LanguageSwitcher className="mt-6" />
              <nav className="flex flex-col gap-1 mt-6">
                {navLinks.map((link) => {
                  const isShowcase = link.href === "/showcase";
                  return (
                    <SheetClose asChild key={link.href}>
                      <GateAwareLink
                        href={link.href}
                        className={`py-3 border-b border-white/5 text-sm tracking-[0.18em] uppercase transition-colors flex items-center gap-1.5 ${
                          isShowcase
                            ? "text-primary hover:text-primary/80"
                            : "text-foreground/70 hover:text-foreground"
                        }`}
                      >
                        {isShowcase && <Sparkles className="w-3.5 h-3.5" />}
                        {link.label}
                      </GateAwareLink>
                    </SheetClose>
                  );
                })}
              </nav>
            </SheetContent>
          </Sheet>
        </div>
        </div>

        {/* Center: wordmark */}
        <GateAwareLink href="/" className="flex items-center gap-2.5 shrink-0 justify-self-center">
          <img src="/clock-mark-transparent.png" alt="" className="h-7 w-7 md:h-8 md:w-8 object-contain opacity-90" />
          <span className="font-display text-xl md:text-2xl tracking-[0.26em] md:tracking-[0.3em] uppercase whitespace-nowrap">Clockwise</span>
        </GateAwareLink>

        {/* Right: controls */}
        <div className="flex items-center justify-end gap-4 md:gap-5 min-w-0">
          <LanguageSwitcher className="hidden lg:flex" />
          <GateAwareLink href="/concierge" className="hidden lg:flex text-xs tracking-[0.18em] uppercase text-foreground/65 hover:text-foreground transition-colors whitespace-nowrap">
            {t.header.concierge}
          </GateAwareLink>

          {searchOpen ? (
            <form onSubmit={submitSearch} className="hidden lg:flex items-center gap-2">
              <input
                ref={searchInputRef}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onBlur={() => { if (!searchQuery) setSearchOpen(false); }}
                placeholder={t.header.searchPlaceholder}
                className="w-36 xl:w-48 bg-transparent border-b border-white/20 focus:border-primary/50 outline-none text-sm font-light py-1 transition-colors placeholder:text-muted-foreground/40"
              />
              <button type="submit" aria-label={t.header.search} className="text-foreground/60 hover:text-foreground transition-colors shrink-0">
                <Search className="w-4 h-4" />
              </button>
              <button type="button" onClick={() => { setSearchOpen(false); setSearchQuery(""); }} className="text-foreground/40 hover:text-foreground transition-colors shrink-0">
                <X className="w-4 h-4" />
              </button>
            </form>
          ) : (
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              aria-label={t.header.search}
              className="hidden lg:block text-foreground/60 hover:text-foreground transition-colors"
            >
              <Search className="w-[22px] h-[22px]" />
            </button>
          )}

          <GateAwareLink href="/account" className="text-foreground/60 hover:text-foreground transition-colors">
            <User className="w-[22px] h-[22px]" />
          </GateAwareLink>
          <GateAwareLink href="/cart" className="flex items-center text-foreground/60 hover:text-foreground transition-colors">
            <ShoppingBag className="w-[22px] h-[22px]" />
            {itemCount > 0 && (
              <span className="text-[12px] tracking-widest ml-1 text-primary">
                {itemCount}
              </span>
            )}
          </GateAwareLink>
        </div>
      </div>
    </header>
  );
}
