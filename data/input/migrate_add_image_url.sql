-- Adds image_url to clockwise.products.
-- Run once, then use scripts/assign_product_images.py to apply the canonical
-- one-image-per-brand mapping from app/utils/product_images.py.

ALTER TABLE clockwise.products ADD COLUMN IF NOT EXISTS image_url TEXT;
