import { useLanguage } from "@/lib/i18n/context";
import { GateAwareLink } from "./gate-aware-link";

export function Footer() {
  const { t } = useLanguage();

  return (
    <footer className="border-t border-white/5 bg-background pt-28 pb-16">
      <div className="container mx-auto px-4 md:px-8 lg:px-16">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-12 mb-24">
          <div className="col-span-1 md:col-span-1">
            <div className="flex items-center gap-3 mb-8">
              <img src="/clock-mark-transparent.png" alt="" className="h-6 w-6 object-contain opacity-80" />
              <span className="font-display text-2xl tracking-[0.35em] uppercase">Clockwise</span>
            </div>
            <p className="font-serif font-light text-foreground/60 text-base leading-relaxed max-w-xs" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
              {t.footer.tagline}
            </p>
          </div>

          <div>
            <h4 className="font-display text-[11px] tracking-[0.3em] uppercase text-primary/70 mb-8">{t.footer.boutique}</h4>
            <ul className="space-y-4">
              <li><GateAwareLink href="/collection" className="text-[12px] tracking-widest uppercase text-muted-foreground/60 hover:text-foreground transition-colors">{t.footer.allTimepieces}</GateAwareLink></li>
              <li><GateAwareLink href="/brands" className="text-[12px] tracking-widest uppercase text-muted-foreground/60 hover:text-foreground transition-colors">{t.footer.maisons}</GateAwareLink></li>
              <li><GateAwareLink href="/concierge" className="text-[12px] tracking-widest uppercase text-muted-foreground/60 hover:text-foreground transition-colors">{t.footer.privateConcierge}</GateAwareLink></li>
            </ul>
          </div>

          <div>
            <h4 className="font-display text-[11px] tracking-[0.3em] uppercase text-primary/70 mb-8">{t.footer.clientServices}</h4>
            <ul className="space-y-4">
              <li><GateAwareLink href="/faq" className="text-[12px] tracking-widest uppercase text-muted-foreground/60 hover:text-foreground transition-colors">{t.footer.faq}</GateAwareLink></li>
              <li><GateAwareLink href="/returns" className="text-[12px] tracking-widest uppercase text-muted-foreground/60 hover:text-foreground transition-colors">{t.footer.returnsWarranty}</GateAwareLink></li>
              <li><GateAwareLink href="/track" className="text-[12px] tracking-widest uppercase text-muted-foreground/60 hover:text-foreground transition-colors">{t.footer.trackOrder}</GateAwareLink></li>
            </ul>
          </div>

          <div>
            <h4 className="font-display text-[11px] tracking-[0.3em] uppercase text-primary/70 mb-8">{t.footer.maison}</h4>
            <ul className="space-y-4">
              <li><GateAwareLink href="/about" className="text-[12px] tracking-widest uppercase text-muted-foreground/60 hover:text-foreground transition-colors">{t.footer.ourHeritage}</GateAwareLink></li>
              <li><span className="text-[12px] tracking-widest uppercase text-muted-foreground/40">{t.footer.location}</span></li>
            </ul>
          </div>
        </div>

        <div className="border-t border-white/5 pt-12 flex flex-col md:flex-row justify-between items-center gap-8">
          <p className="text-[12px] tracking-[0.2em] uppercase text-muted-foreground/40">
            {t.footer.copyright(new Date().getFullYear())}
          </p>
          <div className="flex items-center gap-8">
            <GateAwareLink href="/showcase" className="text-[12px] tracking-[0.2em] uppercase text-muted-foreground/30 hover:text-muted-foreground transition-colors">{t.footer.aboutThisProject}</GateAwareLink>
            <GateAwareLink href="/admin" className="text-[12px] tracking-[0.2em] uppercase text-muted-foreground/30 hover:text-muted-foreground transition-colors">{t.footer.systemAccess}</GateAwareLink>
          </div>
        </div>
      </div>
    </footer>
  );
}
