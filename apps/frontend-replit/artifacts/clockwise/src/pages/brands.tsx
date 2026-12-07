import { useListBrands } from "@workspace/api-client-react";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/lib/i18n/context";

export default function Brands() {
  const { data: rawBrands, isLoading } = useListBrands();
  const { t } = useLanguage();
  // Guarded rather than trusting the declared response type: a non-JSON
  // response with an HTTP 200 (e.g. an auth/gate page served in place of
  // the real API response) is not an array, and .map() on a non-array
  // throws instead of just rendering an empty grid.
  const brands = Array.isArray(rawBrands) ? rawBrands : undefined;

  return (
    <div className="container mx-auto px-4 py-16">
      <div className="max-w-3xl mx-auto text-center mb-16">
        <h1 className="font-serif text-4xl mb-6">{t.brands.title}</h1>
        <p className="text-muted-foreground leading-relaxed">
          {t.brands.subtitle}
        </p>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3, 4, 5, 6].map(i => (
            <div key={i} className="h-48 bg-white/5 animate-pulse"></div>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {brands?.map((brand) => (
            <Link key={brand.id} href={`/collection?brand=${encodeURIComponent(brand.name)}`} className="group">
              <div className="bg-secondary/30 border border-white/5 p-8 h-full flex flex-col justify-between hover:bg-secondary/50 hover:border-white/10 transition-colors">
                <div>
                  <div className="text-xs tracking-widest text-primary uppercase mb-4">{brand.country}</div>
                  <h2 className="font-serif text-2xl mb-4">{brand.name}</h2>
                  {brand.description && (
                    <p className="text-sm text-muted-foreground line-clamp-3 mb-6 font-light">
                      {brand.description}
                    </p>
                  )}
                </div>
                <div className="flex items-center justify-between mt-auto pt-6 border-t border-white/5">
                  <span className="text-sm text-muted-foreground group-hover:text-foreground transition-colors">
                    {brand.productCount} {brand.productCount === 1 ? t.brands.piece : t.brands.pieces}
                  </span>
                  <span className="text-xs tracking-widest uppercase text-primary opacity-0 group-hover:opacity-100 transition-opacity">
                    {t.brands.explore}
                  </span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}

      <div className="mt-24 text-center bg-secondary/20 p-12 border border-white/5">
        <h2 className="font-serif text-2xl mb-4">{t.brands.ctaTitle}</h2>
        <p className="text-muted-foreground mb-8 max-w-xl mx-auto">
          {t.brands.ctaBody}
        </p>
        <Link href="/concierge">
          <Button className="rounded-none px-8 py-6 text-sm tracking-widest uppercase bg-primary text-primary-foreground">
            {t.brands.contactConcierge}
          </Button>
        </Link>
      </div>
    </div>
  );
}
