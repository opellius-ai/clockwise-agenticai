"""Canonical product-image assignment for the fictional Clockwise brands.

Every seeded brand owns one complete-watch image exclusively. Products from
the same brand may share that brand image, but an image is never reused by
another brand. Keeping the mapping here makes database assignments and API
fallbacks agree.
"""

from __future__ import annotations

BRAND_IMAGE_URLS: dict[str, str] = {
    "Verdier & Fils": "/images/catalog/verdier-blue-tan-chronograph.webp",
    "Château Solane": "/images/catalog/chateau-rose-gold-dress.webp",
    "Belmont Chronométrie": "/images/catalog/belmont-silver-mesh.webp",
    "Aurelian Genève": "/images/real/chrono-silver-wood.jpg",
    "Castellane Frères": "/images/catalog/castellane-silver-small-seconds.webp",
    "Solenne Manufacture": "/images/catalog/solenne-navy-moonphase.webp",
    "Fontenay & Roux": "/images/catalog/fontenay-midnight-chronograph.webp",
    "Vertholt Genève": "/images/real/vintage-rosegold-rhinestone.jpg",
    "Grandval Chronographes": "/images/real/minimalist-rosegold-wood.jpg",
    "Le Marchal": "/images/real/skeleton-black-rubber.jpg",
    "Auberon & Vance": "/images/catalog/auberon-rose-oval.webp",
    "Delacroix Manufacture": "/images/catalog/delacroix-octagonal-blue.webp",
    "Reinholt Genève": "/images/catalog/reinholt-bronze-field.webp",
    "Sterling & Ravel": "/images/catalog/sterling-ice-blue-art-deco.webp",
    "Northgate Horlogerie": "/images/hero.webp",
    "Voss & Delarue": "/images/catalog/voss-black-gmt.webp",
    "Ambroise Genève": "/images/catalog/ambroise-black-chronograph.webp",
    "Beaumont & Cie": "/images/real/elegant-octagon-floral.jpg",
    "Sablonneux Frères": "/images/catalog/sablonneux-emerald-diver.webp",
    "Wren & Castellan": "/images/catalog/wren-titanium-skeleton.webp",
    "Montclair Genève": "/images/catalog/montclair-titanium-sector.webp",
    "Hautval Manufacture": "/images/catalog/hautval-blue-diver.webp",
    "Rousseau & Vane": "/images/catalog/rousseau-gold-guilloche.webp",
    "Sévigné Chronométrie": "/images/catalog/sevigne-worldtimer.webp",
}


if len(BRAND_IMAGE_URLS) != len(set(BRAND_IMAGE_URLS.values())):
    raise RuntimeError("Each Clockwise brand must have an exclusive product image")


def brand_image_url(brand: str) -> str:
    """Return a representative image for a seeded Clockwise brand.

    Raising for an unknown brand prevents a newly added brand from silently
    borrowing another brand's photograph.
    """

    try:
        return BRAND_IMAGE_URLS[brand]
    except KeyError as exc:
        raise ValueError(
            f"No image configured for brand {brand!r}"
        ) from exc
