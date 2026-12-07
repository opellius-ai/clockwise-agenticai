-- Adds image_description to clockwise.products.
-- Run once, then use scripts/describe_product_images.py to populate it from
-- a vision model on Ollama Cloud. Internal-only column: it is exposed only
-- through the concierge's dedicated appearance-search path and is never
-- included in normal storefront product payloads.

ALTER TABLE clockwise.products ADD COLUMN IF NOT EXISTS image_description TEXT;
