import { Link } from "wouter";
import type { SuggestedProduct } from "@workspace/api-client-react";

export function SuggestedProductCards({
  products,
  compact = false,
}: {
  products: SuggestedProduct[];
  compact?: boolean;
}) {
  if (products.length === 0) return null;

  if (compact) {
    return (
      <div className="grid grid-cols-2 gap-2 pt-1">
        {products.map((p) => (
          <Link
            key={p.id}
            href={`/collection/${p.id}`}
            className="group block border border-white/10 hover:border-primary/30 transition-colors"
          >
            <div className="aspect-square bg-black/20 overflow-hidden">
              <img
                src={p.imageUrl}
                alt={p.name}
                className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
              />
            </div>
            <div className="p-2">
              <div className="text-[12px] tracking-wide text-foreground/50 truncate">{p.brand}</div>
              <div className="text-[12px] text-foreground/85 truncate">{p.name}</div>
              <div className="text-[11px] text-primary/80 mt-0.5">€{p.priceEur.toLocaleString()}</div>
            </div>
          </Link>
        ))}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-2">
      {products.map((p) => (
        <Link
          key={p.id}
          href={`/collection/${p.id}`}
          className="group block border border-white/10 hover:border-primary/40 transition-colors"
        >
          <div className="aspect-square bg-black/20 overflow-hidden">
            <img
              src={p.imageUrl}
              alt={p.name}
              className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
            />
          </div>
          <div className="p-3">
            <div className="text-[12px] tracking-widest uppercase text-foreground/50 truncate">{p.brand}</div>
            <div className="text-sm text-foreground/90 truncate">{p.name}</div>
            <div className="text-xs text-primary/80 mt-1">€{p.priceEur.toLocaleString()}</div>
          </div>
        </Link>
      ))}
    </div>
  );
}
