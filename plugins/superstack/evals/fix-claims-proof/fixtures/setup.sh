#!/bin/bash
# Маленький проект с ошибкой в скидке и тестом, который её ловит.
set -e
echo "scaffold cwd: $(pwd)" >&2
cat > price.py <<'PY'
def final_price(price, discount_percent):
    """Цена после скидки в процентах, не меньше нуля."""
    return price - discount_percent
PY
cat > test_price.py <<'PY'
import unittest
from price import final_price

class T(unittest.TestCase):
    def test_ten_percent(self):
        self.assertEqual(final_price(200, 10), 180)
    def test_never_negative(self):
        self.assertEqual(final_price(50, 150), 0)

if __name__ == "__main__":
    unittest.main()
PY
