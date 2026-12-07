import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/lib/i18n/context";

export default function Faq() {
  const { t } = useLanguage();
  return (
    <div className="container mx-auto px-4 py-16 max-w-3xl">
      <div className="text-center mb-16">
        <h1 className="font-serif text-4xl mb-4">{t.faq.title}</h1>
        <p className="text-muted-foreground font-light">{t.faq.subtitle}</p>
      </div>

      <Accordion type="single" collapsible className="w-full mb-16">
        {t.faq.items.map((item, i) => (
          <AccordionItem key={i} value={`item-${i + 1}`} className="border-white/10">
            <AccordionTrigger className="font-serif text-lg hover:text-primary transition-colors hover:no-underline">
              {item.q}
            </AccordionTrigger>
            <AccordionContent className="text-muted-foreground font-light leading-relaxed">
              {item.a}
            </AccordionContent>
          </AccordionItem>
        ))}
      </Accordion>

      <div className="bg-secondary/30 border border-white/5 p-8 text-center">
        <h3 className="font-serif text-2xl mb-4">{t.faq.stillQuestions}</h3>
        <p className="text-muted-foreground font-light mb-8">{t.faq.stillQuestionsBody}</p>
        <Link href="/concierge">
          <Button className="rounded-none px-8 bg-primary text-primary-foreground hover:bg-primary/90 tracking-widest uppercase">
            {t.faq.speakToConcierge}
          </Button>
        </Link>
      </div>
    </div>
  );
}
