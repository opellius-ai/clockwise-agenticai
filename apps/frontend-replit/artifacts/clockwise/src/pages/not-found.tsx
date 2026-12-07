import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/lib/i18n/context";

export default function NotFound() {
  const { t } = useLanguage();
  return (
    <div className="min-h-[80vh] flex items-center justify-center bg-background">
      <div className="container px-4 text-center max-w-lg">
        <h1 className="font-serif text-9xl text-primary/20 mb-6">404</h1>
        <h2 className="font-serif text-3xl mb-4">{t.notFound.title}</h2>
        <p className="text-muted-foreground font-light mb-10 leading-relaxed">
          {t.notFound.body}
        </p>

        <div className="flex flex-col sm:flex-row justify-center gap-4">
          <Link href="/">
            <Button className="w-full sm:w-auto rounded-none px-8 py-6 text-sm tracking-widest uppercase bg-primary text-primary-foreground hover:bg-primary/90">
              {t.notFound.returnHome}
            </Button>
          </Link>
          <Link href="/collection">
            <Button variant="outline" className="w-full sm:w-auto rounded-none px-8 py-6 text-sm tracking-widest uppercase border-white/20 hover:bg-white/5">
              {t.notFound.viewCollection}
            </Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
