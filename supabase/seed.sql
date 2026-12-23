BEGIN;

INSERT INTO categories (name, slug)
VALUES
  ('상의', 'top'),
  ('하의', 'bottom'),
  ('아우터', 'outer'),
  ('원피스/세트', 'dress'),
  ('액세서리', 'acc'),
  ('가방', 'bag'),
  ('신발', 'shoes');

INSERT INTO products (
  name,
  category_id,
  price,
  sale_price,
  is_featured,
  thumbnail_url
)
VALUES
  (
    '베이직 크롭 티셔츠',
    (SELECT id FROM categories WHERE slug = 'top'),
    29900,
    19900,
    TRUE,
    'https://picsum.photos/seed/vibe-basic-crop-tee/900/1140'
  ),
  (
    '와이드 데님 팬츠',
    (SELECT id FROM categories WHERE slug = 'bottom'),
    39900,
    NULL,
    TRUE,
    'https://picsum.photos/seed/vibe-wide-denim-pants/900/1140'
  ),
  (
    '오버핏 코튼 자켓',
    (SELECT id FROM categories WHERE slug = 'outer'),
    59900,
    NULL,
    TRUE,
    'https://picsum.photos/seed/vibe-cotton-jacket/900/1140'
  ),
  (
    '플로럴 미디 원피스',
    (SELECT id FROM categories WHERE slug = 'dress'),
    45900,
    NULL,
    TRUE,
    'https://picsum.photos/seed/vibe-floral-midi-dress/900/1140'
  );

INSERT INTO product_options (
  product_id,
  color,
  size,
  stock,
  additional_price
)
SELECT
  (SELECT id FROM products WHERE name = '베이직 크롭 티셔츠'),
  options.color,
  options.size,
  20,
  0
FROM (
  VALUES
    ('블랙', 'S'),
    ('블랙', 'M'),
    ('블랙', 'L'),
    ('화이트', 'S'),
    ('화이트', 'M'),
    ('화이트', 'L'),
    ('베이지', 'S'),
    ('베이지', 'M'),
    ('베이지', 'L')
) AS options(color, size);

COMMIT;
