import { Button } from "@/components/ui/button";
import { ShieldCheck, ArrowRight } from "lucide-react";
import { Link } from "wouter";
import { useLanguage } from "@/lib/i18n/context";

export default function Returns() {
  const { t } = useLanguage();
  return (
    <div className="container mx-auto px-4 py-16 max-w-4xl">
      <div className="text-center mb-16">
        <ShieldCheck className="w-12 h-12 text-primary mx-auto mb-6" />
        <h1 className="font-serif text-4xl mb-4">{t.returns.title}</h1>
        <p className="text-muted-foreground font-light max-w-2xl mx-auto">
          {t.returns.subtitle}
        </p>
      </div>

      <div className="space-y-16">
        {/* Warranty */}
        <section>
          <h2 className="font-serif text-2xl mb-6 text-primary border-b border-white/10 pb-4">{t.returns.warrantyTitle}</h2>
          <div className="prose prose-invert prose-p:font-light prose-p:leading-relaxed max-w-none text-muted-foreground">
            <p>
              {t.returns.warranty1}
            </p>
            <p>
              {t.returns.warrantyExclusionsIntro}
            </p>
            <ul>
              {t.returns.warrantyExclusions.map((line, i) => <li key={i}>{line}</li>)}
            </ul>
            <p>
              {t.returns.warranty2}
            </p>
          </div>
        </section>

        {/* Returns */}
        <section>
          <h2 className="font-serif text-2xl mb-6 text-primary border-b border-white/10 pb-4">{t.returns.returnsTitle}</h2>
          <div className="prose prose-invert prose-p:font-light prose-p:leading-relaxed max-w-none text-muted-foreground">
            <p>
              {t.returns.returns1}
            </p>
            <p>
              {t.returns.returnsEligibleIntro}
            </p>
            <ul>
              {t.returns.returnsEligible.map((line, i) => <li key={i}>{line}</li>)}
            </ul>
            <p>
              {t.returns.returns2}
            </p>
          </div>
        </section>

        {/* Form Placeholder */}
        <section className="bg-secondary/30 border border-white/5 p-8 mt-12">
          <h3 className="font-serif text-xl mb-6">{t.returns.formTitle}</h3>
          <p className="text-sm text-muted-foreground font-light mb-6">
            {t.returns.formBody}
          </p>
          <Link href="/concierge">
            <Button className="rounded-none bg-primary text-primary-foreground hover:bg-primary/90 uppercase tracking-widest text-sm px-8">
              {t.returns.contactConcierge} <ArrowRight className="w-4 h-4 ml-2" />
            </Button>
          </Link>
        </section>
      </div>
    </div>
  );
}
