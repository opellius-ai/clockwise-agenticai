import { Button } from "@/components/ui/button";
import { Link } from "wouter";
import { useLanguage } from "@/lib/i18n/context";

export default function About() {
  const { t } = useLanguage();
  return (
    <div>
      {/* Hero */}
      <section className="relative h-[60vh] min-h-[400px] sm:min-h-[500px] flex items-center justify-center overflow-hidden">
        <div className="absolute inset-0 z-0">
          <img
            src="/images/hero.webp"
            alt="Clockwise Heritage"
            className="w-full h-full object-cover object-center opacity-30 grayscale"
          />
          <div className="absolute inset-0 bg-background/80" />
        </div>

        <div className="relative z-10 container mx-auto px-4 text-center max-w-4xl">
          <h1 className="font-serif text-4xl md:text-6xl mb-6">{t.about.heroTitle}</h1>
          <p className="text-lg md:text-xl text-muted-foreground font-light leading-relaxed">
            {t.about.heroSubtitle}
          </p>
        </div>
      </section>

      {/* Philosophy */}
      <section className="py-24 bg-background">
        <div className="container mx-auto px-4 max-w-4xl space-y-16">
          <div className="space-y-6">
            <h2 className="font-serif text-3xl text-primary">{t.about.philosophyTitle}</h2>
            <p className="text-muted-foreground leading-relaxed text-lg font-light">
              {t.about.philosophy1}
            </p>
            <p className="text-muted-foreground leading-relaxed text-lg font-light">
              {t.about.philosophy2}
            </p>
          </div>

          <div className="space-y-6">
            <h2 className="font-serif text-3xl text-primary">{t.about.standardTitle}</h2>
            <p className="text-muted-foreground leading-relaxed text-lg font-light">
              {t.about.standard1}
            </p>
            <p className="text-muted-foreground leading-relaxed text-lg font-light">
              {t.about.standard2}
            </p>
          </div>
        </div>
      </section>

      {/* Process */}
      <section className="py-24 bg-secondary">
        <div className="container mx-auto px-4 max-w-5xl">
          <h2 className="font-serif text-4xl text-center mb-16">{t.about.processTitle}</h2>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-12">
            <div className="space-y-4">
              <div className="text-primary text-sm tracking-widest uppercase border-b border-primary/20 pb-4">{t.about.step1Eyebrow}</div>
              <h3 className="font-serif text-2xl">{t.about.step1Title}</h3>
              <p className="text-muted-foreground leading-relaxed font-light">
                {t.about.step1Body}
              </p>
            </div>

            <div className="space-y-4">
              <div className="text-primary text-sm tracking-widest uppercase border-b border-primary/20 pb-4">{t.about.step2Eyebrow}</div>
              <h3 className="font-serif text-2xl">{t.about.step2Title}</h3>
              <p className="text-muted-foreground leading-relaxed font-light">
                {t.about.step2Body}
              </p>
            </div>

            <div className="space-y-4">
              <div className="text-primary text-sm tracking-widest uppercase border-b border-primary/20 pb-4">{t.about.step3Eyebrow}</div>
              <h3 className="font-serif text-2xl">{t.about.step3Title}</h3>
              <p className="text-muted-foreground leading-relaxed font-light">
                {t.about.step3Body}
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="py-32 bg-background border-t border-white/5">
        <div className="container mx-auto px-4 text-center max-w-2xl">
          <h2 className="font-serif text-3xl mb-6">{t.about.ctaTitle}</h2>
          <p className="text-muted-foreground mb-10 leading-relaxed">
            {t.about.ctaBody}
          </p>
          <div className="flex flex-col sm:flex-row justify-center gap-4">
            <Link href="/collection">
              <Button className="w-full sm:w-auto rounded-none px-12 py-6 text-sm tracking-widest uppercase bg-primary text-primary-foreground hover:bg-primary/90">
                {t.about.viewCollection}
              </Button>
            </Link>
            <Link href="/concierge">
              <Button variant="outline" className="w-full sm:w-auto rounded-none px-12 py-6 text-sm tracking-widest uppercase border-white/20 hover:bg-white/5">
                {t.about.contactConcierge}
              </Button>
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
