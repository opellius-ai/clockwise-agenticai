-- Adds customer-facing audience context to the existing seeded catalogue.
-- The database keeps `unisex` as its stable machine value while the
-- storefront presents that category as “Mixed”. Safe to run more than once.

UPDATE clockwise.products
SET description = description ||
    CASE gender
        WHEN 'men' THEN
            ' Curated for the men''s collection, with balanced proportions and a confident everyday presence.'
        WHEN 'women' THEN
            ' Curated for the women''s collection, combining refined proportions with versatile daily wear.'
        WHEN 'unisex' THEN
            ' Curated for the mixed collection, with versatile proportions suited to a wide range of wrists and personal styles.'
    END,
    updated_at = NOW()
WHERE description NOT LIKE '%Curated for the % collection,%';
